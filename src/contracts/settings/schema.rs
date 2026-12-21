// The pinned upstream config crate does not yet include the clip offset.
use crate::contracts::browser::clip_time::START_FROM;
pub use skwd_config::schema::{
    DefaultValue, NumberBounds, Setting, SettingSpec, ValueKind, boolean_default, setting,
};
#[cfg(test)]
pub use skwd_config::schema::{normalize_value, number_default};

const START: SettingSpec = SettingSpec::text(START_FROM, "");

pub fn find(path: &str) -> Option<&'static SettingSpec> {
    if path == START_FROM { Some(&START) } else { skwd_config::schema::find(path) }
}

pub fn value_kind(path: &str) -> Option<ValueKind> {
    if path == START_FROM { Some(START.kind) } else { skwd_config::schema::value_kind(path) }
}

pub fn text_default(path: &str) -> Option<&'static str> {
    if path == START_FROM { Some("") } else { skwd_config::schema::text_default(path) }
}
