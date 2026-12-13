#![forbid(unsafe_code)]
use serde::{Deserialize, Serialize};
use serde_json::Value;
use sha2::{Digest, Sha256};
use std::collections::BTreeSet;
use unicode_normalization::is_nfc;

#[derive(Debug, thiserror::Error)]
pub enum Error {
    #[error("invalid: {0}")]
    Invalid(String),
    #[error("conflict: {0}")]
    Conflict(String),
    #[error("integrity: {0}")]
    Integrity(String),
    #[error("storage: {0}")]
    Storage(String),
    #[error("bad JSON: {0}")]
    Json(#[from] serde_json::Error),
    #[error("I/O: {0}")]
    Io(#[from] std::io::Error),
}
pub type Result<T> = std::result::Result<T, Error>;
pub fn invalid<T>(why: &str) -> Result<T> {
    Err(Error::Invalid(why.into()))
}
pub fn digest(b: &[u8]) -> String {
    format!("sha256:{:x}", Sha256::digest(b))
}
pub fn hex_id(s: &str) -> Result<&str> {
    s.strip_prefix("sha256:")
        .filter(|h| {
            h.len() == 64
                && h.bytes()
                    .all(|b| b.is_ascii_hexdigit() && !b.is_ascii_uppercase())
        })
        .ok_or_else(|| Error::Invalid("SHA-256 digest".into()))
}

#[derive(Clone, Debug, Serialize, Deserialize, PartialEq, Eq, PartialOrd, Ord)]
#[serde(try_from = "String", into = "String")]
pub struct Id(String);
impl TryFrom<String> for Id {
    type Error = Error;
    fn try_from(s: String) -> Result<Self> {
        if s.len() > 200
            || s.is_empty()
            || !s.as_bytes()[0].is_ascii_alphanumeric()
            || !s
                .bytes()
                .all(|c| c.is_ascii_alphanumeric() || b".-_:#".contains(&c))
        {
            return invalid("identifier");
        }
        Ok(Self(s))
    }
}
impl From<Id> for String {
    fn from(id: Id) -> Self {
        id.0
    }
}
impl Id {
    pub fn as_str(&self) -> &str {
        &self.0
    }
}

#[derive(Clone, Debug, Deserialize, Serialize, PartialEq, Eq, PartialOrd, Ord)]
#[serde(deny_unknown_fields)]
pub struct Link {
    pub relation: String,
    pub target: String,
    // Omission keeps existing serialized records and proposal digests unchanged.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub project: Option<Id>,
}

#[derive(Debug, Clone, Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
pub struct Record {
    pub id: Id,
    pub rev: u32,
    pub kind: String,
    pub project: Id,
    pub text: String,
    pub locator: String,
    #[serde(default)]
    pub links: Vec<Link>,
    #[serde(default)]
    pub artifact: Option<String>,
    #[serde(default)]
    pub meta: Value,
}
pub fn pin(s: &str) -> Result<(&str, u32)> {
    let (id, v) = s
        .rsplit_once('@')
        .ok_or_else(|| Error::Invalid("pinned id@rev required".into()))?;
    Id::try_from(id.to_string())?;
    let n = v
        .parse::<u32>()
        .map_err(|_| Error::Invalid("revision".into()))?;
    if n == 0 || v != n.to_string() {
        return invalid("positive revision required");
    }
    Ok((id, n))
}
fn valid_meta(v: &Value, depth: usize) -> bool {
    depth <= 32
        && match v {
            Value::Object(m) => m.iter().all(|(k, v)| is_nfc(k) && valid_meta(v, depth + 1)),
            Value::Array(a) => a.iter().all(|v| valid_meta(v, depth + 1)),
            Value::String(s) => is_nfc(s),
            Value::Number(n) => n.is_i64(),
            _ => true,
        }
}
impl Record {
    pub fn key(&self) -> String {
        format!("{}@{}", self.id.as_str(), self.rev)
    }
    pub fn canonical(&mut self) -> Result<String> {
        if !matches!(
            self.kind.as_str(),
            "method"
                | "claim"
                | "implementation"
                | "evidence"
                | "artifact"
                | "source"
                | "assumption"
                | "dataset"
                | "decision"
                | "question"
                | "task"
                | "attempt"
                | "run"
                | "concept"
                | "result"
                | "observation"
                | "definition"
                | "conjecture"
                | "axiom"
        ) {
            return invalid("record kind");
        }
        if self.rev == 0
            || self.text.trim().is_empty()
            || self.text.len() > 131072
            || self.locator.trim().is_empty()
            || self.locator.len() > 1024
            || self.links.len() > 2048
            || !is_nfc(&self.text)
            || !is_nfc(&self.locator)
            || self.text.contains('\0')
            || self.locator.chars().any(char::is_control)
            || !(self.meta.is_null() || self.meta.is_object())
            || !valid_meta(&self.meta, 0)
        {
            return invalid("invalid revision, text, locator or metadata");
        }
        if let Some(hash) = &self.artifact {
            hex_id(hash)?;
        }
        self.links.sort();
        let mut links = BTreeSet::new();
        for l in &self.links {
            pin(&l.target)?;
            if let Some(project) = &l.project {
                if project == &self.project
                    || !matches!(
                        l.relation.as_str(),
                        "uses"
                            | "requires"
                            | "cites"
                            | "derives_from"
                            | "implements"
                            | "related_to"
                            | "candidate_for"
                    )
                {
                    return invalid(
                        "cross-project link must name another project and a dependency relation",
                    );
                }
            }
            if !matches!(
                l.relation.as_str(),
                "requires"
                    | "uses"
                    | "implements"
                    | "cites"
                    | "derives_from"
                    | "generated"
                    | "supports"
                    | "challenges"
                    | "related_to"
                    | "candidate_for"
                    | "tests"
                    | "goal"
            ) || !links.insert(l)
                || l.target == self.key()
            {
                return invalid("relation, duplicate or self-edge");
            }
            if matches!(l.relation.as_str(), "supports" | "challenges") && self.kind != "evidence" {
                return invalid("evidence relation");
            }
        }
        let body = serde_json::to_string(self)?;
        if body.len() > 524288 {
            return invalid("record exceeds 512 KiB");
        }
        Ok(body)
    }
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn malformed_pins() {
        for v in ["abc", "x@0", "x@01", "x@-1", "../x@1", "x@y@1"] {
            assert!(pin(v).is_err())
        }
    }
    #[test]
    fn no_float() {
        assert!(!valid_meta(&serde_json::json!({"scope":1.2}), 0));
    }
}
