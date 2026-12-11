//! Environment-variable feature flags for GPU CPU-overhead optimizations.
//! Every optimization defaults to ON; set `<FLAG>=0` or `<FLAG>=off` to
//! disable it for A/B testing without rebuilding.

use std::sync::OnceLock;

#[inline]
pub(crate) fn env_bool(cell: &OnceLock<bool>, var: &str, label: &str) -> bool {
    *cell.get_or_init(|| {
        let on = flag_on(std::env::var_os(var).as_deref());
        tracing::info!(on, "perf: {label} ({var})");
        on
    })
}

/// Whether a flag's value leaves its optimization on: unset, or anything but
/// `0` / `off`. The value is trimmed first: `set LARP_OPT_COPY_BATCH=0 ` in a
/// `.cmd` keeps the space, and the switch must still turn the path off.
fn flag_on(value: Option<&std::ffi::OsStr>) -> bool {
    value
        .and_then(|v| v.to_str())
        .map(str::trim)
        .is_none_or(|v| v != "0" && !v.eq_ignore_ascii_case("off"))
}

#[inline]
pub(crate) fn fast_heap_tables() -> bool {
    static ON: OnceLock<bool> = OnceLock::new();
    env_bool(&ON, "LARP_FAST_HEAP_TABLES", "fast heap table cache")
}

#[inline]
pub(crate) fn opt_copy_batch() -> bool {
    static ON: OnceLock<bool> = OnceLock::new();
    env_bool(&ON, "LARP_OPT_COPY_BATCH", "copy-upload batching & coalescing")
}

#[inline]
pub(crate) fn opt_view_mirror() -> bool {
    static ON: OnceLock<bool> = OnceLock::new();
    env_bool(&ON, "LARP_OPT_VIEW_MIRROR", "descriptor view mirror fast path")
}

#[inline]
pub(crate) fn opt_list_reuse() -> bool {
    static ON: OnceLock<bool> = OnceLock::new();
    env_bool(&ON, "LARP_OPT_LIST_REUSE", "command-list reset/recycle fast path")
}

#[inline]
pub(crate) fn opt_release_held() -> bool {
    static ON: OnceLock<bool> = OnceLock::new();
    env_bool(
        &ON,
        "LARP_OPT_RELEASE_HELD",
        "non-blocking release_held + bounded COM reaper",
    )
}

/// Whether to install the title's native fence wait detour on supported builds.
/// Defaults to OFF (`false`) unless `LARP_OPT_FENCE_WAIT=1` / `on` because
/// 1 ms `WaitOnAddress` scheduler sleep timeouts add ~2.0 ms/frame to `non-prep`
/// on 8C/16T Zen 3 at 100% console draw density.
pub fn opt_fence_wait() -> bool {
    static ON: OnceLock<bool> = OnceLock::new();
    *ON.get_or_init(|| {
        let on = std::env::var_os("LARP_OPT_FENCE_WAIT")
            .and_then(|v| v.to_str().map(|s| s.trim().to_owned()))
            .is_some_and(|v| v == "1" || v.eq_ignore_ascii_case("on") || v.eq_ignore_ascii_case("true"));
        tracing::info!(on, "perf: title fence wait (LARP_OPT_FENCE_WAIT)");
        on
    })
}

#[inline]
pub(crate) fn opt_skip_untouched_lists() -> bool {
    static ON: OnceLock<bool> = OnceLock::new();
    env_bool(
        &ON,
        "LARP_OPT_SKIP_UNTOUCHED_LISTS",
        "skip submitting untouched title command lists",
    )
}

#[inline]
pub(crate) fn opt_state_dedup() -> bool {
    static ON: OnceLock<bool> = OnceLock::new();
    env_bool(
        &ON,
        "LARP_OPT_STATE_DEDUP",
        "redundant fixed-function/input/pipeline state dedup",
    )
}

#[inline]
pub(crate) fn opt_shadow_cache() -> bool {
    static ON: OnceLock<bool> = OnceLock::new();
    env_bool(
        &ON,
        "LARP_OPT_SHADOW_CACHE",
        "expanded lock-free TLS shadow cache",
    )
}

#[inline]
pub fn opt_fast_subrender() -> bool {
    static ON: OnceLock<bool> = OnceLock::new();
    env_bool(
        &ON,
        "LARP_OPT_FAST_SUBRENDER",
        "zero-alloc pipeline tracking + SWAR dynamic slot scan + per-block global table locks",
    )
}

#[inline]
pub fn opt_nt_safecopy() -> bool {
    static ON: OnceLock<bool> = OnceLock::new();
    env_bool(
        &ON,
        "LARP_OPT_NT_SAFECOPY",
        "AVX2 non-temporal streaming safecopy + prefetch",
    )
}

#[inline]
pub(crate) fn opt_fast_shader_stage() -> bool {
    static ON: OnceLock<bool> = OnceLock::new();
    env_bool(
        &ON,
        "LARP_OPT_FAST_SHADER_STAGE",
        "zero-lock Shader::translated/try_release_container + direct Stage::translated pointer",
    )
}

/// Defaults to OFF (`false`) unless `LARP_OPT_FAST_SHAPE_HASH=1` / `on`
/// because a 4096-slot inline-`Shape` TLS array (`557 KiB`) exceeds Zen 3's
/// `512 KiB` per-core L2 cache (+2.4 ms `non-prep` in 1-by-1 A/B).
#[inline]
pub(crate) fn opt_fast_shape_hash() -> bool {
    static ON: OnceLock<bool> = OnceLock::new();
    *ON.get_or_init(|| {
        let on = std::env::var_os("LARP_OPT_FAST_SHAPE_HASH")
            .and_then(|v| v.to_str().map(|s| s.trim().to_owned()))
            .is_some_and(|v| v == "1" || v.eq_ignore_ascii_case("on") || v.eq_ignore_ascii_case("true"));
        tracing::info!(on, "perf: 4-way ILP shape_hash + 4096-slot TLS SHAPE_NUMBERS (LARP_OPT_FAST_SHAPE_HASH)");
        on
    })
}

#[inline]
pub(crate) fn opt_fast_regions() -> bool {
    static ON: OnceLock<bool> = OnceLock::new();
    env_bool(
        &ON,
        "LARP_OPT_FAST_REGIONS",
        "committed GRAPHICS_HEAP in-place safecopy + skip dead non-diagnostics region counters",
    )
}

#[inline]
pub(crate) fn opt_tls_pieces_kept() -> bool {
    static ON: OnceLock<bool> = OnceLock::new();
    env_bool(
        &ON,
        "LARP_OPT_TLS_PIECES_KEPT",
        "lock-free TLS piece shadow cache + atomic raw-ptr precheck on KeptSlots",
    )
}

#[inline]
pub(crate) fn opt_striped_draw_counts() -> bool {
    static ON: OnceLock<bool> = OnceLock::new();
    env_bool(
        &ON,
        "LARP_OPT_STRIPED_DRAW_COUNTS",
        "cache-line-striped per-thread DRAWN and DISPATCHED counters",
    )
}

#[inline]
pub(crate) fn opt_heapfeed_fast() -> bool {
    static ON: OnceLock<bool> = OnceLock::new();
    env_bool(
        &ON,
        "LARP_OPT_HEAPFEED_FAST",
        "cached non-NT scratch copies without zero-fill + unlocked parallel large fed-heap uploads",
    )
}

#[inline]
pub(crate) fn opt_fast_descriptor() -> bool {
    static ON: OnceLock<bool> = OnceLock::new();
    env_bool(
        &ON,
        "LARP_OPT_FAST_DESCRIPTOR",
        "4096-stripe descriptor seqlock + inline Entry kept_key + immortal fed keep_shown + buffer_seq Memo",
    )
}

#[cfg(test)]
mod tests {
    use super::flag_on;
    use std::ffi::OsStr;

    #[test]
    fn unset_or_other_values_leave_the_optimization_on() {
        assert!(flag_on(None));
        assert!(flag_on(Some(OsStr::new("1"))));
        assert!(flag_on(Some(OsStr::new("on"))));
        assert!(flag_on(Some(OsStr::new(""))));
    }

    #[test]
    fn zero_or_off_turn_it_off_even_with_spaces() {
        for v in ["0", "off", "OFF", "Off", "0 ", " 0", "off ", "\t0\r\n"] {
            assert!(
                !flag_on(Some(OsStr::new(v))),
                "{v:?} should turn the flag off"
            );
        }
    }
}
