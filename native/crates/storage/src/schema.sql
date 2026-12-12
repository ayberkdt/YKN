CREATE TABLE batches(seq INTEGER PRIMARY KEY AUTOINCREMENT, actor TEXT NOT NULL, request_id TEXT UNIQUE NOT NULL,
    recorded_at INTEGER NOT NULL, fingerprint TEXT NOT NULL, action TEXT NOT NULL CHECK(action IN ('accept','reject')));
CREATE TABLE proposals(pid TEXT PRIMARY KEY, body TEXT NOT NULL, decision INTEGER REFERENCES batches(seq));
CREATE TABLE revisions(
    pin TEXT PRIMARY KEY, entity TEXT NOT NULL, rev INTEGER CHECK(rev>0), kind TEXT NOT NULL,
    project TEXT NOT NULL, seq INTEGER NOT NULL REFERENCES batches(seq),
    pid TEXT UNIQUE NOT NULL REFERENCES proposals(pid), parent TEXT REFERENCES revisions(pin),
    artifact TEXT, UNIQUE(entity,rev));
CREATE INDEX current_entity ON revisions(entity,seq DESC);
CREATE INDEX projects ON revisions(project,kind,seq);
CREATE TABLE edges(src TEXT REFERENCES revisions(pin), relation TEXT NOT NULL,
    dst TEXT REFERENCES revisions(pin), PRIMARY KEY(src,relation,dst));
CREATE INDEX incoming ON edges(dst,relation,src);
CREATE VIRTUAL TABLE search USING fts5(pin UNINDEXED, text, tokenize='unicode61');
PRAGMA user_version=1;
