//! 移到另一个顶层文件夹 (W7, step two): a sidebar drop, 移动到 or a drop on a folder card whose
//! folder is in another top-level folder than what moves. `Home::move_across` writes it there
//! and sends the original to its own 回收站; the window saves the open page first, lists again
//! and keeps a moved page open.
use crate::app::{View, Workspace};
use crate::file_history::{Across, Record};
use crate::ui::ToastKind;
use gpui::*;

impl Workspace {
    /// Whether putting `id` under `parent` (a folder, or a top-level folder's row) takes it out of
    /// its top-level folder.
    pub(crate) fn crosses_tops(&self, id: &str, parent: Option<&str>) -> bool {
        let (from, to) = (self.store.top_of(id), parent.and_then(|p| self.store.top_of(p)));
        from.is_some() && to.is_some() && from != to
    }

    /// `ids` into `parent` of another top-level folder, on the window's next turn (a drop ends
    /// without the window at hand).
    pub(crate) fn move_across(&mut self, ids: Vec<String>, parent: String, cx: &mut Context<Self>) {
        let window = self.window;
        cx.spawn(async move |this, cx| {
            let _ = window.update(cx, |_, window, cx| { let _ = this.update(cx, |w, cx| w.move_across_now(ids, parent, window, cx)); });
        }).detach();
    }

    fn move_across_now(&mut self, ids: Vec<String>, parent: String, window: &mut Window, cx: &mut Context<Self>) {
        if self.store.file_task_busy() || self.file_history.busy { return; }
        let (later, to) = (ids.clone(), parent.clone());
        if self.after_tree_writes(move |w, window, cx| w.move_across_now(later, to, window, cx)) { return; }
        let tree = crate::tree::Tree::new(&self.entries);
        let moving: Vec<String> = ids.iter().flat_map(|id| tree.subtree(id)).collect();
        if self.edited_elsewhere(&moving, window, cx) { return; }
        // The open page is written first, moving or not: a mention in it may be rewritten.
        if self.current.is_some() {
            let (later, to) = (ids.clone(), parent.clone());
            if !self.save_before(cx, move |w, window, cx| w.move_across_now(later, to, window, cx)) { return; }
        }
        let open = self.current.clone();
        let place = self.row_name(&parent);
        let Some(guard) = self.store.begin_file_task() else { return };
        let (mut reopen, mut failed, mut moved, mut relinked) = (None, None, vec![], 0);
        for id in &ids {
            match self.store.move_across(id, &parent) {
                Ok(m) => {
                    if let Some(c) = open.as_ref().and_then(|o| m.ids.get(o)) { reopen = Some(c.clone()) }
                    relinked += m.relinked;
                    moved.push(Across { original: id.clone(), copy: m.copy, parent: parent.clone(), ids: m.ids });
                }
                Err(e) => { failed = Some(e); break }
            }
        }
        drop(guard);
        self.remember_across(moved, crate::settings::tr("移到另一个文件夹", "Move to another folder"));
        self.across_landed(&moving, reopen, relinked > 0, Some(parent), window, cx);
        match failed {
            None => self.show_toast(&moved_note(&place, relinked), cx),
            Some(e) => self.show_toast_kind(ToastKind::Error, &crate::localized_format!("移动失败：{}", "Could not move: {}", crate::settings::diagnostic(&e.to_string())), cx),
        }
        cx.notify();
    }

    /// What the sidebar calls row `id`: a folder's name, or a top-level folder's.
    fn row_name(&self, id: &str) -> String {
        if let Some(e) = self.entries.iter().find(|e| e.id == id) { return e.title.clone(); }
        let key = id.strip_prefix("top:").unwrap_or(id);
        self.store.top_folders().into_iter().find(|f| f.0 == key).map(|f| f.1).unwrap_or_default()
    }

    /// ⌘Z (or ⇧⌘Z) on a cross-folder move: each copy goes to its 回收站 and its original comes
    /// back from its own, or the original goes across again. What cannot be done stays where it was
    /// in the history, the rest moves on.
    pub(crate) fn run_across_history(&mut self, record: Record, redo: bool, window: &mut Window, cx: &mut Context<Self>) {
        let tree = crate::tree::Tree::new(&self.entries);
        let going: Vec<String> = record.across.iter().flat_map(|a| tree.subtree(if redo { &a.original } else { &a.copy })).collect();
        if self.edited_elsewhere(&going, window, cx) { self.file_history.requests.clear(); return; }
        let Some(guard) = self.store.begin_file_task() else { self.file_history.requests.clear(); return };
        let open = self.current.clone();
        let (mut reopen, mut failed, mut done, mut relinked) = (None, None, record.clone(), 0);
        done.across.clear();
        let mut rest = record.across.clone();
        if !redo { rest.reverse(); }
        while let Some(mut a) = (!rest.is_empty()).then(|| rest.remove(0)) {
            let result = if redo {
                self.store.move_across(&a.original, &a.parent).map(|m| { a.copy = m.copy; a.ids = m.ids; m.relinked })
            } else { self.store.move_back(&a.copy, &a.original, &a.ids) };
            match result { Ok(n) => relinked += n, Err(e) => { rest.insert(0, a); failed = Some(e); break; } }
            // The open page, if it moved: where it is now.
            let to = open.as_ref().and_then(|o| if redo { a.ids.get(o).cloned() } else { a.ids.iter().find(|(_, c)| *c == o).map(|(k, _)| k.clone()) });
            if to.is_some() { reopen = to; }
            done.across.push(a);
        }
        drop(guard);
        if !redo { done.across.reverse(); rest.reverse(); }
        let label = record.label;
        let mut stay = record;
        stay.across = rest;
        self.across_done(done, stay, redo);
        self.across_landed(&going, reopen, relinked > 0, None, window, cx);
        match failed {
            None => self.show_toast(&format!("{}{}", if redo { crate::settings::tr("已重做：", "Redone: ") } else { crate::settings::tr("已撤销：", "Undone: ") }, label), cx),
            Some(e) => {
                self.file_history.requests.clear();
                self.show_toast_kind(ToastKind::Error, &crate::localized_format!("无法撤销移动：{}", "Could not undo the move: {}", crate::settings::diagnostic(&e.to_string())), cx);
            }
        }
        cx.notify();
    }

    /// Whether another window is editing one of `ids`, said in a toast.
    fn edited_elsewhere(&mut self, ids: &[String], window: &Window, cx: &mut Context<Self>) -> bool {
        for handle in cx.windows().into_iter().filter(|w| w.window_id() != window.window_handle().window_id()) {
            if let Some(handle) = handle.downcast::<Workspace>()
                && handle.update(cx, |ws, _, _| ws.current.as_ref().is_some_and(|id| ids.contains(id))).unwrap_or(false)
            {
                self.show_toast_kind(ToastKind::Error, crate::settings::tr("请先关闭正在编辑这些文档的其他窗口，再移动", "Close the other windows editing these pages first, then move them"), cx);
                return true;
            }
        }
        false
    }

    /// The sidebar after pages in `gone` left for another top-level folder: listed again, the
    /// open page closed if it went, or opened where it is now (`reopen`); read again when
    /// mentions were rewritten (`relinked`), as one in it may be.
    fn across_landed(&mut self, gone: &[String], mut reopen: Option<String>, relinked: bool, expand: Option<String>, window: &mut Window, cx: &mut Context<Self>) {
        if relinked && reopen.is_none() && let Some(c) = self.current.clone().filter(|c| self.store.has(c)) {
            reopen = Some(c);
            self.save_task = None; self.unsaved = false; self.current = None; self.editor = None; self.editor_sub = None;
        }
        if self.current.as_ref().is_some_and(|c| !self.store.has(c)) {
            self.save_task = None; self.unsaved = false; self.current = None; self.editor = None; self.editor_sub = None;
        }
        if self.folder_current.as_ref().is_some_and(|f| gone.contains(f)) { self.folder_current = None; if self.view == View::Folder { self.view = View::Default; } }
        self.entries.set(self.store.list());
        self.trash = self.store.list_trash();
        self.sort();
        if let Some(p) = expand { self.expanded.insert(p); }
        match &reopen { Some(n) => self.open(n, window, cx), None if self.current.is_none() && self.view == View::Doc => self.view = View::Default, None => {} }
        self.sync_sub_pages(cx);
    }
}

/// The toast after a move: where it went, and that links to it still lead there.
fn moved_note(place: &str, relinked: usize) -> String {
    let place = crate::settings::display_title(place);
    match relinked {
        0 => crate::localized_format!("已移到“{}”。按 ⌘Z 可以撤销。", "Moved to “{}”. Press ⌘Z to undo.", place),
        1 => crate::localized_format!("已移到“{}”。另外 1 篇文档里指向它的链接已更新。", "Moved to “{}”. 1 page that links to it was updated.", place),
        n => crate::localized_format!("已移到“{}”。另外 {} 篇文档里指向它的链接已更新。", "Moved to “{}”. {} pages that link to it were updated.", place, n),
    }
}
