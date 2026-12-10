//! Where every thread is: `LARP_STACKS=<seconds>[,<seconds>...]` prints
//! each thread's unwound stack as `module+rva` that many seconds after
//! [`dump_stacks_on_schedule`], to find what a title waits on.

use std::ffi::c_void;

use windows_sys::Wdk::System::Threading::{
    NtQueryInformationThread, ThreadBasicInformation, ThreadQuerySetWin32StartAddress,
};
use windows_sys::Win32::Foundation::{CloseHandle, HANDLE, INVALID_HANDLE_VALUE, LocalFree};
use windows_sys::Win32::System::Diagnostics::Debug::{
    CONTEXT, CONTEXT_FULL_AMD64, GetThreadContext, ReadProcessMemory,
};
use windows_sys::Win32::System::Diagnostics::ToolHelp::{
    CreateToolhelp32Snapshot, TH32CS_SNAPTHREAD, THREADENTRY32, Thread32First, Thread32Next,
};
use windows_sys::Win32::System::Threading::{
    GetCurrentProcess, GetCurrentProcessId, GetCurrentThreadId, GetThreadDescription, OpenThread, ResumeThread,
    SuspendThread, THREAD_GET_CONTEXT, THREAD_QUERY_INFORMATION, THREAD_SUSPEND_RESUME,
};

use crate::crash::{MAX_FRAMES, locate, unwind_copy};

/// The most of a stack copied for a walk ([`frames_of`]), and the zeros after.
const COPY_BYTES: usize = 512 << 10;
const COPY_SLACK: usize = 64 << 10;

thread_local! {
    /// A walking thread's copy of the stack it walks, made before any suspend.
    static COPY: std::cell::RefCell<Vec<u8>> = std::cell::RefCell::new(vec![0; COPY_BYTES + COPY_SLACK]);
}

/// Reads `LARP_STACKS` and, if set, starts a thread that prints every
/// thread's stack at each listed time (seconds from now).
pub fn dump_stacks_on_schedule() {
    let Ok(list) = std::env::var("LARP_STACKS") else {
        return;
    };
    let times = parse_times(&list);
    let start = std::time::Instant::now();
    std::thread::spawn(move || {
        for at in times {
            std::thread::sleep(at.saturating_sub(start.elapsed()));
            dump_stacks();
        }
    });
}

/// Parses the comma-separated seconds of `LARP_STACKS` into sorted
/// durations. Non-finite or overflowing values saturate to
/// [`std::time::Duration::MAX`] instead of panicking (which would kill the
/// dump thread and print no stacks at all); finite negatives clamp to
/// zero, as before (non-finite values, including `-inf`, saturate to MAX).
fn parse_times(list: &str) -> Vec<std::time::Duration> {
    let mut times: Vec<std::time::Duration> = list
        .split(',')
        .filter_map(|t| t.trim().parse::<f64>().ok())
        .map(|t| {
            if !t.is_finite() {
                std::time::Duration::MAX
            } else if t <= 0.0 {
                std::time::Duration::ZERO
            } else if t >= u64::MAX as f64 {
                std::time::Duration::MAX
            } else {
                std::time::Duration::from_secs_f64(t)
            }
        })
        .collect();
    times.sort();
    times
}

/// `THREAD_BASIC_INFORMATION` (ntddk).
#[repr(C)]
struct BasicInfo {
    exit_status: i32,
    teb: *const usize,
    client_id: [usize; 2],
    affinity: usize,
    priority: i32,
    base_priority: i32,
}

/// `GetThreadContext` wants a 16-byte aligned context.
#[repr(C, align(16))]
struct Aligned(CONTEXT);

/// Prints every other thread's stack to stderr. Each thread is suspended
/// only while its context is read and unwound into a buffer allocated
/// beforehand (it may hold the heap lock).
pub fn dump_stacks() {
    // SAFETY: plain queries and a snapshot of this process's threads.
    let (me, process, snapshot) = unsafe {
        (
            GetCurrentThreadId(),
            GetCurrentProcessId(),
            CreateToolhelp32Snapshot(TH32CS_SNAPTHREAD, 0),
        )
    };
    if snapshot == INVALID_HANDLE_VALUE {
        return;
    }
    let mut ids = Vec::new();
    // SAFETY: zeroed is a valid THREADENTRY32; its size is set before use.
    let mut entry: THREADENTRY32 = unsafe { std::mem::zeroed() };
    entry.dwSize = size_of::<THREADENTRY32>() as u32;
    // SAFETY: `snapshot` is open; `entry` is sized.
    let mut more = unsafe { Thread32First(snapshot, &mut entry) } != 0;
    while more {
        if entry.th32OwnerProcessID == process && entry.th32ThreadID != me {
            ids.push(entry.th32ThreadID);
        }
        // SAFETY: as above.
        more = unsafe { Thread32Next(snapshot, &mut entry) } != 0;
    }
    // SAFETY: we opened it.
    unsafe { CloseHandle(snapshot) };
    eprintln!("larp: stacks of {} threads", ids.len());
    for id in ids {
        // SAFETY: opens a thread of our own process.
        let thread = unsafe {
            OpenThread(
                THREAD_SUSPEND_RESUME | THREAD_GET_CONTEXT | THREAD_QUERY_INFORMATION,
                0,
                id,
            )
        };
        if thread.is_null() {
            continue;
        }
        let (frames, (priority, base)) = frames_of(thread);
        eprintln!(
            "  thread {id} \"{}\" start {} priority {priority} (base {base})",
            name_of(thread),
            locate(start_of(thread))
        );
        for (i, pc) in frames.into_iter().enumerate() {
            eprintln!("    #{i:<2} {}", locate(pc as usize));
        }
        // SAFETY: we opened it.
        unsafe { CloseHandle(thread) };
    }
}

/// The thread's frames and its current and base scheduling priority (0-31).
fn frames_of(thread: HANDLE) -> (Vec<u64>, (i32, i32)) {
    let mut frames = Vec::with_capacity(MAX_FRAMES);
    // The copy's buffer is made now, before the suspend below (a suspended
    // thread may hold the heap's lock).
    COPY.with(|_| ());
    let mut info: BasicInfo = BasicInfo {
        exit_status: 0,
        teb: std::ptr::null(),
        client_id: [0; 2],
        affinity: 0,
        priority: 0,
        base_priority: 0,
    };
    // SAFETY: writes `info`, whose layout and size are the system's.
    let status = unsafe {
        NtQueryInformationThread(
            thread,
            ThreadBasicInformation,
            (&raw mut info).cast(),
            size_of::<BasicInfo>() as u32,
            std::ptr::null_mut(),
        )
    };
    if status != 0 || info.teb.is_null() {
        return (frames, (0, 0));
    }
    // SAFETY: the TEB of a live thread of this process: its NT_TIB holds
    // the stack base at +8 and the stack limit at +0x10.
    let (high, low) = unsafe { (info.teb.add(1).read(), info.teb.add(2).read()) };
    // SAFETY: zeroed is a valid CONTEXT.
    let mut context = Aligned(unsafe { std::mem::zeroed() });
    context.0.ContextFlags = CONTEXT_FULL_AMD64;
    // The stack is copied while the thread is suspended and unwound after
    // the resume, in the copy (`unwind_copy`): unwinding the live stack can
    // read pages the thread never committed and fault. The read goes through
    // the kernel, which fails where memory is missing instead of faulting;
    // the buffer was made before the suspend.
    COPY.with(|copy| {
        let mut copy = copy.borrow_mut();
        let mut got = None;
        // SAFETY: suspends, reads and resumes a thread that is not this one;
        // nothing between suspend and resume allocates or takes a lock the
        // thread could hold.
        unsafe {
            if SuspendThread(thread) == u32::MAX {
                return;
            }
            if GetThreadContext(thread, &mut context.0) != 0 {
                let rsp = context.0.Rsp as usize;
                let want = high.saturating_sub(rsp).min(COPY_BYTES);
                let mut read = 0usize;
                let ok = rsp >= low
                    && want > 0
                    && ReadProcessMemory(
                        GetCurrentProcess(),
                        rsp as *const c_void,
                        copy.as_mut_ptr().cast(),
                        want,
                        &mut read,
                    ) != 0;
                got = Some(if ok { want } else { read });
            }
            ResumeThread(thread);
        }
        if let Some(len) = got {
            copy[len..].fill(0);
            unwind_copy(context.0, &copy, len, &mut frames);
        }
    });
    (frames, (info.priority, info.base_priority))
}

fn start_of(thread: HANDLE) -> usize {
    let mut start = 0usize;
    // SAFETY: writes one pointer-sized start address.
    unsafe {
        NtQueryInformationThread(
            thread,
            ThreadQuerySetWin32StartAddress,
            (&raw mut start).cast(),
            size_of::<usize>() as u32,
            std::ptr::null_mut(),
        )
    };
    start
}

fn name_of(thread: HANDLE) -> String {
    let mut name = std::ptr::null_mut();
    // SAFETY: the system allocates the string; we free it with LocalFree.
    unsafe {
        if GetThreadDescription(thread, &mut name) < 0 || name.is_null() {
            return String::new();
        }
        let len = (0..).take_while(|&i| *name.add(i) != 0).count();
        let text = String::from_utf16_lossy(std::slice::from_raw_parts(name, len));
        LocalFree(name.cast::<c_void>());
        text
    }
}

#[repr(C)]
#[derive(Clone, Copy, Default)]
struct FileTime {
    low: u32,
    high: u32,
}

impl FileTime {
    fn as_100ns(self) -> u64 {
        (u64::from(self.high) << 32) | u64::from(self.low)
    }
}

#[link(name = "kernel32")]
unsafe extern "system" {
    fn GetThreadTimes(
        thread: HANDLE,
        creation: *mut FileTime,
        exit: *mut FileTime,
        kernel: *mut FileTime,
        user: *mut FileTime,
    ) -> i32;
}

fn thread_times_ms(thread: HANDLE) -> (f64, f64) {
    let (mut c, mut e, mut k, mut u) = (
        FileTime::default(),
        FileTime::default(),
        FileTime::default(),
        FileTime::default(),
    );
    // SAFETY: valid thread handle and stack pointers.
    let ok = unsafe { GetThreadTimes(thread, &mut c, &mut e, &mut k, &mut u) };
    if ok == 0 {
        return (0.0, 0.0);
    }
    (u.as_100ns() as f64 / 10_000.0, k.as_100ns() as f64 / 10_000.0)
}

fn snapshot_thread_ids(me: u32, process: u32) -> Vec<u32> {
    let mut ids = Vec::new();
    // SAFETY: snapshot of current process's threads.
    let snapshot = unsafe { CreateToolhelp32Snapshot(TH32CS_SNAPTHREAD, 0) };
    if snapshot == INVALID_HANDLE_VALUE {
        return ids;
    }
    // SAFETY: zeroed THREADENTRY32 with dwSize initialized.
    let mut entry: THREADENTRY32 = unsafe { std::mem::zeroed() };
    entry.dwSize = size_of::<THREADENTRY32>() as u32;
    let mut more = unsafe { Thread32First(snapshot, &mut entry) } != 0;
    while more {
        if entry.th32OwnerProcessID == process && entry.th32ThreadID != me {
            ids.push(entry.th32ThreadID);
        }
        more = unsafe { Thread32Next(snapshot, &mut entry) } != 0;
    }
    unsafe { CloseHandle(snapshot) };
    ids
}

fn is_os_wait_frame(loc: &str) -> bool {
    let low = loc.to_ascii_lowercase();
    low.starts_with("ntdll.dll+")
        || low.starts_with("win32u.dll+")
        || low.starts_with("kernelbase.dll+")
        || low.starts_with("kernel32.dll+")
}

/// Opt-in live CPU sampling profiler (`LARP_CPU_PROFILE=<delay_s>,<duration_s>,<interval_ms>,<out_path>`).
/// Zero overhead when unset. Captures per-thread `GetThreadTimes` (user + kernel ms)
/// plus active-CPU leaf/inclusive stacks and wait callers across all threads.
pub fn profile_on_schedule() {
    let Ok(spec) = std::env::var("LARP_CPU_PROFILE") else {
        return;
    };
    let parts: Vec<&str> = spec.splitn(4, ',').collect();
    if parts.len() < 4 {
        return;
    }
    let delay_s: f64 = parts[0].trim().parse().unwrap_or(55.0);
    let dur_s: f64 = parts[1].trim().parse().unwrap_or(20.0);
    let interval_ms: u64 = parts[2].trim().parse().unwrap_or(10).max(2);
    let out_path = parts[3].trim().to_owned();
    if out_path.is_empty() {
        return;
    }
    std::thread::spawn(move || {
        use std::collections::{HashMap, HashSet};
        use std::fmt::Write as _;

        std::thread::sleep(std::time::Duration::from_secs_f64(delay_s.max(1.0)));
        let (me, process) = unsafe { (GetCurrentThreadId(), GetCurrentProcessId()) };

        // Thread metadata & initial GetThreadTimes snapshot.
        #[derive(Default)]
        struct TStats {
            name: String,
            start: String,
            u0: f64,
            k0: f64,
            u1: f64,
            k1: f64,
            samples: u32,
            active: u32,
            waiting: u32,
            active_leaf: HashMap<usize, u32>,
            active_incl: HashMap<usize, u32>,
            wait_caller: HashMap<usize, u32>,
        }

        let mut threads: HashMap<u32, TStats> = HashMap::new();
        for id in snapshot_thread_ids(me, process) {
            let h = unsafe { OpenThread(THREAD_QUERY_INFORMATION, 0, id) };
            if h.is_null() {
                continue;
            }
            let (u0, k0) = thread_times_ms(h);
            let name = name_of(h);
            let start = locate(start_of(h));
            unsafe { CloseHandle(h) };
            threads.insert(
                id,
                TStats { name, start, u0, k0, u1: u0, k1: k0, ..Default::default() },
            );
        }

        let mut global_active_leaf: HashMap<usize, u32> = HashMap::new();
        let mut global_active_incl: HashMap<usize, u32> = HashMap::new();
        let mut global_wait_caller: HashMap<usize, u32> = HashMap::new();
        let mut loc_cache: HashMap<usize, String> = HashMap::new();
        let mut resolve = |pc: usize| -> String {
            loc_cache.entry(pc).or_insert_with(|| locate(pc)).clone()
        };

        let t_start = std::time::Instant::now();
        let target_dur = std::time::Duration::from_secs_f64(dur_s.max(1.0));
        let mut sweeps = 0u32;

        while t_start.elapsed() < target_dur {
            sweeps += 1;
            for id in snapshot_thread_ids(me, process) {
                let h = unsafe {
                    OpenThread(
                        THREAD_SUSPEND_RESUME | THREAD_GET_CONTEXT | THREAD_QUERY_INFORMATION,
                        0,
                        id,
                    )
                };
                if h.is_null() {
                    continue;
                }
                let entry = threads.entry(id).or_insert_with(|| {
                    let (u0, k0) = thread_times_ms(h);
                    TStats {
                        name: name_of(h),
                        start: locate(start_of(h)),
                        u0,
                        k0,
                        u1: u0,
                        k1: k0,
                        ..Default::default()
                    }
                });
                let (frames, _) = frames_of(h);
                unsafe { CloseHandle(h) };
                if frames.is_empty() {
                    continue;
                }
                entry.samples += 1;
                let leaf_pc = frames[0] as usize;
                let leaf_loc = resolve(leaf_pc);
                if is_os_wait_frame(&leaf_loc) {
                    entry.waiting += 1;
                    // First non-OS frame is the caller that entered the wait!
                    if let Some(&caller) = frames.iter().skip(1).find(|&&pc| !is_os_wait_frame(&resolve(pc as usize))) {
                        *entry.wait_caller.entry(caller as usize).or_insert(0) += 1;
                        *global_wait_caller.entry(caller as usize).or_insert(0) += 1;
                    }
                } else {
                    entry.active += 1;
                    *entry.active_leaf.entry(leaf_pc).or_insert(0) += 1;
                    *global_active_leaf.entry(leaf_pc).or_insert(0) += 1;
                    let mut seen = HashSet::new();
                    for &pc in frames.iter().take(20) {
                        let pc = pc as usize;
                        if seen.insert(pc) {
                            *entry.active_incl.entry(pc).or_insert(0) += 1;
                            *global_active_incl.entry(pc).or_insert(0) += 1;
                        }
                    }
                }
            }
            std::thread::sleep(std::time::Duration::from_millis(interval_ms));
        }

        let elapsed_s = t_start.elapsed().as_secs_f64();
        for (&id, st) in &mut threads {
            let h = unsafe { OpenThread(THREAD_QUERY_INFORMATION, 0, id) };
            if !h.is_null() {
                let (u1, k1) = thread_times_ms(h);
                st.u1 = u1;
                st.k1 = k1;
                unsafe { CloseHandle(h) };
            }
        }

        let mut report = String::with_capacity(64 << 10);
        let _ = writeln!(
            report,
            "=== LARP LIVE CPU FLAMEGRAPH PROFILE ===\nwindow={elapsed_s:.2}s sweeps={sweeps} threads={}",
            threads.len()
        );

        let mut by_cpu: Vec<(u32, &TStats, f64, f64)> = threads
            .iter()
            .map(|(&id, st)| (id, st, (st.u1 - st.u0).max(0.0), (st.k1 - st.k0).max(0.0)))
            .collect();
        by_cpu.sort_by(|a, b| (b.2 + b.3).partial_cmp(&(a.2 + a.3)).unwrap_or(std::cmp::Ordering::Equal));

        let total_cpu_ms: f64 = by_cpu.iter().map(|x| x.2 + x.3).sum();
        let _ = writeln!(
            report,
            "total_process_cpu={total_cpu_ms:.1}ms ({:.2} active cores avg)\n\n--- TOP THREADS BY REAL CPU TIME (GetThreadTimes) ---",
            total_cpu_ms / (elapsed_s * 1000.0)
        );
        for (id, st, ums, kms) in by_cpu.iter().take(30) {
            let tot = ums + kms;
            let pct_core = tot / (elapsed_s * 10.0);
            let _ = writeln!(
                report,
                "tid={id:6} cpu={tot:7.1}ms (user={ums:7.1}ms kern={kms:5.1}ms | {pct_core:5.1}% of 1 core) active={:4}/{:4} wait={:4} name=\"{}\" start={}",
                st.active, st.samples, st.waiting, st.name, st.start
            );
        }

        let mut top_leaf: Vec<(usize, u32)> = global_active_leaf.into_iter().collect();
        top_leaf.sort_by(|a, b| b.1.cmp(&a.1));
        let _ = writeln!(report, "\n--- TOP 40 ACTIVE CPU LEAF PCs (ALL THREADS) ---");
        for (pc, cnt) in top_leaf.iter().take(40) {
            let _ = writeln!(report, "  {:5}  {}", cnt, resolve(*pc));
        }

        let mut top_incl: Vec<(usize, u32)> = global_active_incl.into_iter().collect();
        top_incl.sort_by(|a, b| b.1.cmp(&a.1));
        let _ = writeln!(report, "\n--- TOP 50 ACTIVE INCLUSIVE STACK PCs (ALL THREADS) ---");
        for (pc, cnt) in top_incl.iter().take(50) {
            let _ = writeln!(report, "  {:5}  {}", cnt, resolve(*pc));
        }

        let mut top_wait: Vec<(usize, u32)> = global_wait_caller.into_iter().collect();
        top_wait.sort_by(|a, b| b.1.cmp(&a.1));
        let _ = writeln!(report, "\n--- TOP 30 WAIT CALLERS (WHO BLOCKED IN OS WAIT) ---");
        for (pc, cnt) in top_wait.iter().take(30) {
            let _ = writeln!(report, "  {:5}  {}", cnt, resolve(*pc));
        }

        let _ = writeln!(report, "\n--- PER-THREAD HOTSPOTS (TOP 14 BUSIEST THREADS) ---");
        for (id, st, ums, kms) in by_cpu.iter().take(14) {
            let _ = writeln!(
                report,
                "\n[tid={id} \"{}\" start={} | user={ums:.1}ms kern={kms:.1}ms | active={}/{} wait={}]",
                st.name, st.start, st.active, st.samples, st.waiting
            );
            let mut tl: Vec<(usize, u32)> = st.active_leaf.iter().map(|(&k, &v)| (k, v)).collect();
            tl.sort_by(|a, b| b.1.cmp(&a.1));
            for (pc, cnt) in tl.iter().take(8) {
                let _ = writeln!(report, "  LEAF {:4}  {}", cnt, resolve(*pc));
            }
            let mut ti: Vec<(usize, u32)> = st.active_incl.iter().map(|(&k, &v)| (k, v)).collect();
            ti.sort_by(|a, b| b.1.cmp(&a.1));
            for (pc, cnt) in ti.iter().take(10) {
                let _ = writeln!(report, "  INCL {:4}  {}", cnt, resolve(*pc));
            }
            let mut tw: Vec<(usize, u32)> = st.wait_caller.iter().map(|(&k, &v)| (k, v)).collect();
            tw.sort_by(|a, b| b.1.cmp(&a.1));
            for (pc, cnt) in tw.iter().take(6) {
                let _ = writeln!(report, "  WAIT {:4}  {}", cnt, resolve(*pc));
            }
        }

        let _ = std::fs::write(&out_path, report);
    });
}

#[cfg(test)]
mod tests {
    use super::parse_times;

    /// Valid inputs are unchanged by the clamp: sorted, exact durations.
    #[test]
    fn parse_times_keeps_valid_values() {
        assert_eq!(
            parse_times("5,2.5"),
            vec![
                std::time::Duration::from_secs_f64(2.5),
                std::time::Duration::from_secs_f64(5.0)
            ]
        );
    }

    /// Non-finite or overflowing values saturate instead of panicking:
    /// pre-fix, `Duration::from_secs_f64(inf)` panicked and killed the dump
    /// thread, so no stacks were ever printed.
    #[test]
    fn parse_times_saturates_non_finite() {
        assert_eq!(
            parse_times("inf,1e30"),
            vec![std::time::Duration::MAX, std::time::Duration::MAX]
        );
    }
}
