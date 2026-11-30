//! 课堂总结 (fork): a lecture summary page from the Wispr Flow summary on the clipboard
//! (`fdl_core::lecture`), from 文件 › 新建课堂总结 or a lecture's card in the schedule. With no
//! summary on the clipboard the page is the same layout, empty, and a toast says how to fill it.

use crate::app::Workspace;
use crate::settings::tr;
use fdl_core::lecture;
use gpui::*;

/// The clipboard's text (the harness's simulated one in scripted runs).
fn clipboard_text(cx: &App) -> Option<String> {
    let fake = crate::clipboard::FAKE_CLIPBOARD.lock().unwrap().clone();
    match fake { Some(f) => Some(f.text), None => cx.read_from_clipboard().and_then(|i| i.text()) }.filter(|t| !t.trim().is_empty())
}

/// "Wykład · 30.11.2026" / "Lecture · 30 Nov 2026": a title for a summary not made for one lecture.
fn dated_title(l: lecture::Lang) -> String {
    let (y, m, d, _, _) = crate::time::civil(crate::time::now());
    const MON: [&str; 12] = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
    match l { lecture::Lang::Pl => format!("Wykład · {d}.{m:02}.{y}"), lecture::Lang::En => format!("Lecture · {d} {} {y}", MON[(m as usize).saturating_sub(1).min(11)]) }
}

impl Workspace {
    /// 新建课堂总结: the page, written into `parent` (None: where 新建文档 puts one), linked to the
    /// lecture `link` when made from the schedule, titled `title` (empty: by today's date).
    pub(crate) fn new_lecture_summary(&mut self, link: Option<crate::schedule::model::Link>, title: String, parent: Option<String>, window: &mut Window, cx: &mut Context<Self>) {
        let text = clipboard_text(cx);
        let found = text.as_deref().is_some_and(lecture::looks_like_summary);
        let title = if title.is_empty() { dated_title(text.as_deref().filter(|_| found).map_or(lecture::Lang::En, lecture::lang_of)) } else { title };
        let doc = lecture::summary(&title, None, text.as_deref());
        let parent = if link.is_none() { parent.or_else(|| self.creation_parent()) } else { parent };
        self.new_linked_doc(link, doc, parent, window, cx);
        if !found { self.show_toast(tr("空白的课堂总结：先复制 Wispr Flow 的总结再新建，会自动填好", "An empty lecture summary. Copy a Wispr Flow summary first and it fills itself in."), cx); }
    }
}
