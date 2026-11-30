//! 课堂总结 (Moss, fork): a lecture summary page. Wispr Flow writes a recorded lecture or
//! class up as plain text: an opening paragraph, then topics, each a line of its own followed by
//! `*` bullets, and often 下一步 ("Następne kroki", "Next steps", lines that start with a
//! `(Name)`) and 决定 ("Podjęte decyzje", "Decisions"). `summary` lays that out as a page: the
//! opening in a callout, a heading per topic, next steps as to-dos with who in bold, decisions in a
//! callout of their own, then room for the student's own notes and questions. With no summary it
//! is the same page, empty, to fill in. Headings follow the summary's language (Polish or English).

use crate::model::{Block, BlockKind, ColorName, Document, Marks, RichText};

/// Whose words the page's own headings are in.
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Lang { Pl, En }

struct Words { topics: &'static str, next: &'static str, decisions: &'static str, notes: &'static str, questions: &'static str, topic: &'static str, by: &'static str }

fn words(l: Lang) -> Words {
    match l {
        Lang::Pl => Words { topics: "Tematy", next: "Następne kroki", decisions: "Podjęte decyzje", notes: "Moje notatki", questions: "Pytania", topic: "Temat", by: "Podsumowanie z Wispr Flow" },
        Lang::En => Words { topics: "Topics", next: "Next steps", decisions: "Key decisions", notes: "My notes", questions: "Questions", topic: "Topic", by: "Summary from Wispr Flow" },
    }
}

/// Polish when it reads Polish: its letters, or its usual headings.
pub fn lang_of(text: &str) -> Lang {
    let pl = text.chars().filter(|c| "ąćęłńóśźżĄĆĘŁŃÓŚŹŻ".contains(*c)).count();
    let lower = text.to_lowercase();
    if pl >= 3 || ["następne kroki", "podjęte decyzje", "semestr", " oraz "].iter().any(|w| lower.contains(w)) { Lang::Pl } else { Lang::En }
}

#[derive(Clone, Copy, PartialEq, Debug)]
enum Section { Topic, Next, Decisions }

fn section_of(heading: &str) -> Section {
    let h = heading.trim().trim_end_matches(':').to_lowercase();
    let any = |ws: &[&str]| ws.iter().any(|w| h == *w || h.starts_with(w));
    if any(&["następne kroki", "kolejne kroki", "zadania", "do zrobienia", "next steps", "action items", "to do", "todo", "follow-ups", "follow ups"]) { Section::Next }
    else if any(&["podjęte decyzje", "decyzje", "ustalenia", "decisions", "key decisions", "decisions made", "takeaways", "key takeaways", "wnioski"]) { Section::Decisions }
    else { Section::Topic }
}

/// A list line's text, without its `*`, `-`, `•` or `–`.
fn bullet(line: &str) -> Option<&str> {
    let t = line.trim_start();
    ["* ", "- ", "• ", "– ", "· "].iter().find_map(|p| t.strip_prefix(p)).map(str::trim)
}

fn para(kind: BlockKind, text: RichText) -> Block { Block::new(kind, text) }

/// `(Name) task` as **Name**: task; any other line as it is.
fn task(line: &str) -> RichText {
    if let Some(rest) = line.strip_prefix('(') && let Some(end) = rest.find(')') && end > 0 {
        let (who, what) = (rest[..end].trim(), rest[end + 1..].trim());
        let mut t = RichText::plain(format!("{who}: {what}"));
        t.update_marks(0..who.len(), |m| m.bold = true);
        return t;
    }
    RichText::plain(line)
}

fn callout(emoji: &str, bg: &str, border: &str, children: Vec<Block>) -> Block {
    Block::new(BlockKind::Callout { emoji: emoji.into(), bg: Some(ColorName(bg.into())), border: Some(ColorName(border.into())), text_color: None }, RichText::default()).with_children(children)
}

fn heading(level: u8, s: &str) -> Block { para(BlockKind::Heading { level, seq_auto: false }, RichText::plain(s)) }

/// What a summary's text holds, in order.
struct Parsed { opening: Vec<String>, sections: Vec<(String, Section, Vec<String>, Vec<String>)> }

fn parse(text: &str) -> Parsed {
    let lines: Vec<&str> = text.lines().map(str::trim_end).collect();
    let mut opening = vec![];
    let mut sections: Vec<(String, Section, Vec<String>, Vec<String>)> = vec![];
    let next_is_bullet = |i: usize| lines[i + 1..].iter().find(|l| !l.trim().is_empty()).is_some_and(|l| bullet(l).is_some());
    for (i, l) in lines.iter().enumerate() {
        let t = l.trim();
        if t.is_empty() { continue }
        if let Some(b) = bullet(t) {
            match sections.last_mut() { Some(s) => s.2.push(b.to_string()), None => sections.push((String::new(), Section::Topic, vec![b.to_string()], vec![])) }
        } else if next_is_bullet(i) || (!opening.is_empty() && t.chars().count() <= 60 && !t.ends_with('.')) {
            sections.push((t.trim_end_matches(':').to_string(), section_of(t), vec![], vec![]));
        } else {
            match sections.last_mut() { Some(s) => s.3.push(t.to_string()), None => opening.push(t.to_string()) }
        }
    }
    Parsed { opening, sections }
}

/// Whether `text` looks like a Wispr Flow summary (a paragraph, then headed lists).
pub fn looks_like_summary(text: &str) -> bool {
    let p = parse(text);
    p.sections.iter().filter(|s| !s.2.is_empty()).count() >= 2
}

/// The lecture summary page titled `title`. `about`: a line under the title (the course and day,
/// when made from the schedule). `text`: the Wispr Flow summary (None or not one: an empty page to
/// fill in).
pub fn summary(title: &str, about: Option<&str>, text: Option<&str>) -> Document {
    let text = text.filter(|t| looks_like_summary(t));
    let lang = text.map_or(Lang::En, lang_of);
    let w = words(lang);
    let mut blocks = vec![];
    let line = [about.unwrap_or_default(), if text.is_some() { w.by } else { "" }].into_iter().filter(|s| !s.is_empty()).collect::<Vec<_>>().join(" · ");
    if !line.is_empty() {
        let mut t = RichText::plain(line);
        let n = t.text.len();
        t.update_marks(0..n, |m: &mut Marks| m.text_color = Some(ColorName("gray".into())));
        blocks.push(para(BlockKind::Text, t));
    }
    let Some(text) = text else {
        blocks.push(callout("💡", "light-blue", "blue", vec![para(BlockKind::Text, RichText::default())]));
        blocks.push(heading(1, w.topics));
        blocks.push(heading(2, w.topic));
        blocks.push(para(BlockKind::Bullet, RichText::default()));
        blocks.push(heading(1, w.next));
        blocks.push(para(BlockKind::Todo { done: false }, RichText::default()));
        blocks.push(heading(1, w.decisions));
        blocks.push(callout("✅", "light-green", "green", vec![para(BlockKind::Bullet, RichText::default())]));
        blocks.push(heading(1, w.notes));
        blocks.push(para(BlockKind::Text, RichText::default()));
        blocks.push(heading(1, w.questions));
        blocks.push(para(BlockKind::Todo { done: false }, RichText::default()));
        return Document { title: RichText::plain(title), icon: Some("🎓".into()), blocks, ..Default::default() };
    };
    let p = parse(text);
    if !p.opening.is_empty() {
        blocks.push(callout("💡", "light-blue", "blue", p.opening.iter().map(|o| para(BlockKind::Text, RichText::plain(o.as_str()))).collect()));
    }
    let mut topics_shown = false;
    for (head, kind, items, prose) in &p.sections {
        match kind {
            Section::Topic => {
                if !topics_shown { blocks.push(heading(1, w.topics)); topics_shown = true; }
                if !head.is_empty() { blocks.push(heading(2, head)); }
                blocks.extend(prose.iter().map(|t| para(BlockKind::Text, RichText::plain(t.as_str()))));
                blocks.extend(items.iter().map(|b| para(BlockKind::Bullet, RichText::plain(b.as_str()))));
            }
            Section::Next => {
                blocks.push(heading(1, head));
                blocks.extend(prose.iter().map(|t| para(BlockKind::Text, RichText::plain(t.as_str()))));
                blocks.extend(items.iter().map(|b| para(BlockKind::Todo { done: false }, task(b))));
            }
            Section::Decisions => {
                blocks.push(heading(1, head));
                let mut inside: Vec<Block> = prose.iter().map(|t| para(BlockKind::Text, RichText::plain(t.as_str()))).collect();
                inside.extend(items.iter().map(|b| para(BlockKind::Bullet, RichText::plain(b.as_str()))));
                blocks.push(callout("✅", "light-green", "green", inside));
            }
        }
    }
    blocks.push(heading(1, w.notes));
    blocks.push(para(BlockKind::Text, RichText::default()));
    blocks.push(heading(1, w.questions));
    blocks.push(para(BlockKind::Todo { done: false }, RichText::default()));
    Document { title: RichText::plain(title), icon: Some("🎓".into()), blocks, ..Default::default() }
}

#[cfg(test)]
mod tests {
    use super::*;

    const PL: &str = "Plan studiów przyjęty z poprawkami: nazwę zmieniono, metody zostają na 2. semestrze.\n\nSemestry 1 i 2: ECTS i metody badawcze\n\n* Podział po 30 ECTS na semestr.\n* Metody rozdzielono na dwa semestry.\n\n\nSemestr 4: obciążenie\n\n* Semestr ma tylko 4 przedmioty.\n\n\nNastępne kroki\n\n* (Joseph Yaw Abodakpi) Wysłać dyrektorowi plan\n* (Wszyscy) Przejrzeć komentarze\n\n\nPodjęte decyzje\n\n* Na 4. semestrze nie dodajemy przedmiotów\n";

    fn kinds(d: &Document) -> Vec<String> {
        d.blocks.iter().map(|b| match &b.kind {
            BlockKind::Heading { level, .. } => format!("h{level} {}", b.text.text),
            BlockKind::Bullet => format!("• {}", b.text.text),
            BlockKind::Todo { .. } => format!("[ ] {}", b.text.text),
            BlockKind::Callout { emoji, .. } => format!("{emoji} {}", b.children.len()),
            _ => format!("p {}", b.text.text),
        }).collect()
    }

    #[test]
    fn a_wispr_flow_summary_becomes_a_lecture_page() {
        assert!(looks_like_summary(PL) && lang_of(PL) == Lang::Pl);
        let d = summary("Ekonomia · 30 lis", Some("Ekonomia · pon. 30 lis"), Some(PL));
        assert_eq!(d.title.text, "Ekonomia · 30 lis");
        assert_eq!(kinds(&d), [
            "p Ekonomia · pon. 30 lis · Podsumowanie z Wispr Flow", "💡 1", "h1 Tematy",
            "h2 Semestry 1 i 2: ECTS i metody badawcze", "• Podział po 30 ECTS na semestr.", "• Metody rozdzielono na dwa semestry.",
            "h2 Semestr 4: obciążenie", "• Semestr ma tylko 4 przedmioty.",
            "h1 Następne kroki", "[ ] Joseph Yaw Abodakpi: Wysłać dyrektorowi plan", "[ ] Wszyscy: Przejrzeć komentarze",
            "h1 Podjęte decyzje", "✅ 1", "h1 Moje notatki", "p ", "h1 Pytania", "[ ] ",
        ]);
        let who = &d.blocks[9].text;
        assert!(who.marks_at(2).bold && !who.marks_at(who.text.len() - 1).bold, "who is in bold, the task is not");
    }

    #[test]
    fn without_a_summary_the_page_is_the_template_to_fill_in() {
        assert!(!looks_like_summary("just a sentence I copied"));
        let d = summary("Lecture", None, Some("just a sentence I copied"));
        assert_eq!(kinds(&d), ["💡 1", "h1 Topics", "h2 Topic", "• ", "h1 Next steps", "[ ] ", "h1 Key decisions", "✅ 1", "h1 My notes", "p ", "h1 Questions", "[ ] "]);
        let en = "We covered supply and demand.\n\nMarkets\n* Prices move.\n* Quantities follow.\n\nNext steps\n* (Me) Read chapter 3\n";
        assert_eq!(lang_of(en), Lang::En);
        assert!(kinds(&summary("Econ", None, Some(en))).contains(&"[ ] Me: Read chapter 3".to_string()));
    }
}
