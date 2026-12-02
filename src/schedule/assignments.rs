//! 作业 as a database (fork): the schedule's assignments live in one 数据库 file of the library
//! (`Assignments.sqlite`), a table of Title · Course · Due · Done, so they can be sorted, filtered and
//! written in like any database, and the schedule reads and writes the same rows. Exams and events
//! stay in `schedule.json`. A row keeps the schedule's id in a hidden column (notes link to it by
//! that id); a row made in the database gets one when the schedule first reads it.
//!
//! Writes are merged, not replaced: the schedule writes only the assignments it changed since it
//! last read the file (`Schedule::seen`), so what was edited in the database meanwhile stays.

use super::model::{Day, Item, Kind, Minute};
use fdl_core::table::{self as tb, Base, Field, FieldType, Record, RecId, SelectOption, Table, Value, View, ViewKind, ViewOpts};
use serde::{Deserialize, Serialize};
use std::collections::{HashMap, HashSet};
use std::path::{Path, PathBuf};

const DAY_MS: i64 = 86_400_000;

/// Where the assignments are: the file, its table and the columns the schedule uses, by id (a
/// column renamed in the database still is the one it was).
#[derive(Clone, Debug, Default, PartialEq, Serialize, Deserialize)]
#[serde(default)]
pub struct Db {
    pub file: PathBuf,
    pub table: u64,
    pub title: u64,
    pub course: u64,
    pub due: u64,
    pub done: u64,
    /// Hidden: the schedule's id of the row, and the note it was added from.
    pub id: u64,
    pub note: u64,
}

/// A day and time as a 日期 cell holds them: wall-clock milliseconds; a whole day is its midnight.
fn to_ms(day: Day, time: Option<Minute>) -> i64 { day * DAY_MS + i64::from(time.unwrap_or(0)) * 60_000 }
fn from_ms(ms: i64) -> (Day, Option<Minute>) {
    let day = ms.div_euclid(DAY_MS);
    let min = (ms - day * DAY_MS) / 60_000;
    (day, (min > 0).then_some(min as Minute))
}

fn text(v: &Value) -> String { match v { Value::Text(s) => s.clone(), _ => String::new() } }

/// A course's colour (`theme::FOLDER_COLORS`, as its classes and folder have it) as the 课程 option
/// slot that looks the same (`table::style::tag_colors`: blue, lime, yellow, orange, rose, pink,
/// purple, cyan, sky, neutral), so its tag matches the schedule.
pub fn slot_of(color: &str) -> Option<u8> {
    Some(match color { "blue" => 0, "green" => 1, "yellow" => 2, "orange" => 3, "red" => 4, "purple" => 6, "gray" => 9, _ => return None })
}

fn slot_in(courses: &[(String, u8)], name: &str) -> Option<u8> { courses.iter().find(|(c, _)| c == name).map(|&(_, s)| s) }

/// The assignments in the file. Rows made in the database are given ids, and 课程 options take
/// their course's colour from `courses` (name, slot), both written back at once. None: the file or
/// its table can't be read.
pub fn read(db: &Db, courses: &[(String, u8)]) -> Option<Vec<Item>> {
    let (mut base, _) = tb::sqlite::load_marked(&db.file).ok()?;
    let t = base.tables.iter_mut().find(|t| t.id == db.table)?;
    let mut given = tb::Dirty::default();
    if let Some(f) = t.field_mut(db.course) {
        for o in &mut f.opts.options {
            if let Some(slot) = slot_in(courses, &o.name) && o.color != slot { o.color = slot; given.schema.insert(db.table); }
        }
    }
    let course = t.field(db.course).cloned();
    let (title, blank) = (t.field(db.title).cloned()?, Table::default());
    let mut out = vec![];
    for r in &mut t.records {
        let mut id = text(r.get(db.id));
        if id.is_empty() { id = super::model::new_id(); r.set(db.id, Value::Text(id.clone())); given.row(t.id, r.id); }
        let (day, time) = match r.get(db.due) { Value::Date(ms) => from_ms(*ms), _ => (tb::field::today().div_euclid(DAY_MS), None) };
        let course = match (r.get(db.course), &course) { (Value::Select(ids), Some(f)) => ids.first().and_then(|o| f.option(*o)).map(|o| o.name.clone()).unwrap_or_default(), (Value::Text(s), _) => s.clone(), _ => String::new() };
        let note = Some(text(r.get(db.note))).filter(|n| !n.is_empty());
        out.push(Item { id, title: tb::field::display(&blank, &title, r.get(db.title)), course, kind: Kind::Assignment, day, time, end: None, done: matches!(r.get(db.done), Value::Bool(true)), note });
    }
    if !given.is_clean() && let Err(e) = tb::sqlite::save(&db.file, &base, &given) { log::warn!("assignments: ids not written: {e}"); }
    Some(out)
}

/// Writes what changed between `seen` (the assignments as last read) and `now`: changed and new
/// rows, and the rows of assignments deleted in the schedule. Rows the schedule never saw stay.
pub fn write(db: &Db, seen: &[Item], now: &[Item], courses: &[(String, u8)]) -> anyhow::Result<()> {
    let before: HashMap<&str, &Item> = seen.iter().map(|i| (i.id.as_str(), i)).collect();
    let changed: Vec<&Item> = now.iter().filter(|i| before.get(i.id.as_str()) != Some(i)).collect();
    let kept: HashSet<&str> = now.iter().map(|i| i.id.as_str()).collect();
    let gone: HashSet<&str> = seen.iter().map(|i| i.id.as_str()).filter(|id| !kept.contains(id)).collect();
    if changed.is_empty() && gone.is_empty() { return Ok(()) }
    let (mut base, _) = tb::sqlite::load_marked(&db.file)?;
    let stamp = tb::field::now();
    let writer = base.writer.0.clone();
    let mut dirty = tb::Dirty::default();
    let ti = base.tables.iter().position(|t| t.id == db.table).ok_or_else(|| anyhow::anyhow!("the assignments table is gone"))?;
    // a course not yet an option of 课程 becomes one, in its course's colour
    let wanted: Vec<String> = changed.iter().map(|i| i.course.clone()).filter(|c| !c.is_empty()).collect();
    for name in wanted {
        let has = base.tables[ti].field(db.course).is_none_or(|f| f.option_named(&name).is_some());
        if has { continue }
        let id = base.new_id();
        if let Some(f) = base.tables[ti].field_mut(db.course) { let color = slot_in(courses, &name).unwrap_or((f.opts.options.len() % 10) as u8); f.opts.options.push(SelectOption { id, name, color }); dirty.schema.insert(db.table); }
    }
    let ids: Vec<u64> = (0..changed.len()).map(|_| base.ids.fresh()).collect();
    let t = &mut base.tables[ti];
    let row_of = |t: &Table, id: &str| t.records.iter().position(|r| text(r.get(db.id)) == id);
    for r in t.records.iter().filter(|r| gone.contains(text(r.get(db.id)).as_str())) { dirty.removed.entry(t.id).or_default().insert(r.id); }
    t.records.retain(|r| !gone.contains(text(r.get(db.id)).as_str()));
    let course = t.field(db.course).cloned();
    for (k, i) in changed.into_iter().enumerate() {
        let at = match row_of(t, &i.id) {
            Some(at) => at,
            None => {
                let ord = tb::order::key_between(t.records.last().map(|r| r.ord.as_str()), None);
                let rid: RecId = ids[k];
                t.records.push(Record { id: rid, created: stamp, created_by: Some(writer.clone()), auto: t.next_auto, ord, ..Default::default() });
                t.next_auto += 1;
                t.records.len() - 1
            }
        };
        let r = &mut t.records[at];
        r.set(db.title, Value::Text(i.title.clone()));
        r.set(db.course, course.as_ref().and_then(|f| f.option_named(&i.course)).map_or(Value::Empty, |o| Value::Select(vec![o.id])));
        r.set(db.due, Value::Date(to_ms(i.day, i.time)));
        r.set(db.done, Value::Bool(i.done));
        r.set(db.id, Value::Text(i.id.clone()));
        r.set(db.note, i.note.clone().map_or(Value::Empty, Value::Text));
        r.modified = stamp;
        r.updated_by = Some(writer.clone());
        dirty.row(t.id, r.id);
    }
    tb::sqlite::save(&db.file, &base, &dirty)
}

/// A new database at `file` holding `items` (the assignments until now); its columns named in the
/// interface language.
pub fn create(file: &Path, items: &[Item], courses: &[(String, u8)], zh: bool) -> anyhow::Result<Db> {
    let n = |z: &str, e: &str| if zh { z.to_string() } else { e.to_string() };
    let mut base = Base::default();
    let field = |base: &mut Base, name: String, ty: FieldType| { let mut opts = tb::field::default_opts(ty); if ty == FieldType::Date { opts.time = true; } Field { id: base.new_id(), name, ty, opts, desc: String::new() } };
    let fields = vec![
        field(&mut base, n("标题", "Title"), FieldType::Text),
        field(&mut base, n("课程", "Course"), FieldType::SingleSelect),
        field(&mut base, n("截止时间", "Due"), FieldType::Date),
        field(&mut base, n("已完成", "Done"), FieldType::Checkbox),
        field(&mut base, "Schedule ID".into(), FieldType::Text),
        field(&mut base, "Note ID".into(), FieldType::Text),
    ];
    let db = Db { file: file.to_path_buf(), table: base.new_id(), title: fields[0].id, course: fields[1].id, due: fields[2].id, done: fields[3].id, id: fields[4].id, note: fields[5].id };
    let view = View { id: base.new_id(), name: n("全部作业", "All assignments"), kind: ViewKind::Grid,
        opts: ViewOpts { hidden: [db.id, db.note].into_iter().collect(), sorts: vec![tb::SortBy { field: db.due, desc: false }], ..Default::default() } };
    base.tables.push(Table { id: db.table, name: n("作业", "Assignments"), fields, records: vec![], views: vec![view], next_auto: 1 });
    tb::sqlite::create(file, &base)?;
    let mine: Vec<Item> = items.iter().filter(|i| i.kind == Kind::Assignment).cloned().collect();
    write(&db, &[], &mine, courses)?;
    Ok(db)
}

/// Where a new assignments database goes: the library's top, named in the interface language,
/// numbered when the name is taken.
pub fn new_file(root: &Path, zh: bool) -> PathBuf {
    let stem = if zh { "作业" } else { "Assignments" };
    (1..).map(|k| root.join(if k == 1 { format!("{stem}.sqlite") } else { format!("{stem} {k}.sqlite") })).find(|p| !p.exists()).unwrap()
}

#[cfg(test)]
mod tests {
    use super::*;

    fn item(id: &str, title: &str, day: Day, time: Option<Minute>) -> Item {
        Item { id: id.into(), title: title.into(), course: "Calculus".into(), kind: Kind::Assignment, day, time, ..Default::default() }
    }

    #[test]
    fn assignments_round_trip_and_edits_in_the_database_stay() {
        let dir = std::env::temp_dir().join(format!("moss-assignments-{}", uuid::Uuid::new_v4()));
        std::fs::create_dir_all(&dir).unwrap();
        let file = new_file(&dir, false);
        let a = item("a", "Problem set 3", 20_400, Some(17 * 60));
        let b = item("b", "Essay draft", 20_402, None);
        let db = create(&file, &[a.clone(), b.clone()], &[], false).unwrap();
        let mut seen = read(&db, &[]).unwrap();
        seen.sort_by(|x, y| x.id.cmp(&y.id));
        assert_eq!(seen, vec![a.clone(), b.clone()], "what went in comes out, the whole day as a whole day");
        // someone ticks b in the database and adds a row there
        let (mut base, _) = tb::sqlite::load_marked(&file).unwrap();
        let t = base.tables.iter_mut().find(|t| t.id == db.table).unwrap();
        let mut dirty = tb::Dirty::default();
        let rb = t.records.iter_mut().find(|r| text(r.get(db.id)) == "b").unwrap();
        rb.set(db.done, Value::Bool(true));
        dirty.row(t.id, rb.id);
        let ord = tb::order::key_between(t.records.last().map(|r| r.ord.as_str()), None);
        t.records.push(Record { id: 77, ord, ..Default::default() });
        t.records.last_mut().unwrap().set(db.title, Value::Text("Read chapter 4".into()));
        dirty.row(t.id, 77);
        tb::sqlite::save(&file, &base, &dirty).unwrap();
        // meanwhile the schedule renames a and deletes nothing: b's tick and the new row stay
        let mut now = seen.clone();
        now[0].title = "Problem set 3 (revised)".into();
        write(&db, &seen, &now, &[]).unwrap();
        let back = read(&db, &[]).unwrap();
        assert!(back.iter().any(|i| i.id == "a" && i.title == "Problem set 3 (revised)"));
        assert!(back.iter().any(|i| i.id == "b" && i.done), "the database's edit stays");
        let new = back.iter().find(|i| i.title == "Read chapter 4").expect("a row made in the database is an assignment");
        assert!(!new.id.is_empty(), "and gets an id");
        assert_eq!(read(&db, &[]).unwrap().iter().find(|i| i.title == "Read chapter 4").unwrap().id, new.id, "kept");
        // deleting in the schedule deletes the row
        let fewer: Vec<Item> = back.iter().filter(|i| i.id != "a").cloned().collect();
        write(&db, &back, &fewer, &[]).unwrap();
        assert!(!read(&db, &[]).unwrap().iter().any(|i| i.id == "a"));
        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    fn course_tags_take_the_course_colour() {
        let dir = std::env::temp_dir().join(format!("moss-assignments-{}", uuid::Uuid::new_v4()));
        std::fs::create_dir_all(&dir).unwrap();
        let file = new_file(&dir, false);
        let psych = |id: &str| Item { course: "Psychology".into(), ..item(id, "Reading response", 20_400, None) };
        // made before courses had colours: Calculus takes slot 0, Psychology slot 1
        let db = create(&file, &[item("a", "Problem set", 20_400, None), psych("b")], &[], false).unwrap();
        let slot = |name: &str| {
            let (base, _) = tb::sqlite::load_marked(&file).unwrap();
            base.tables.iter().find(|t| t.id == db.table).unwrap().field(db.course).unwrap().option_named(name).unwrap().color
        };
        assert_eq!(slot("Psychology"), 1);
        let courses = vec![("Calculus".to_string(), slot_of("blue").unwrap()), ("Psychology".to_string(), slot_of("purple").unwrap()), ("History".to_string(), slot_of("orange").unwrap())];
        // reading recolours the existing options and writes it back
        let seen = read(&db, &courses).unwrap();
        assert_eq!((slot("Calculus"), slot("Psychology")), (0, 6));
        // a new course's option starts in its colour
        let mut now = seen.clone();
        now.push(Item { course: "History".into(), ..item("c", "Essay", 20_401, None) });
        write(&db, &seen, &now, &courses).unwrap();
        assert_eq!(slot("History"), 3);
        let _ = std::fs::remove_dir_all(&dir);
    }
}
