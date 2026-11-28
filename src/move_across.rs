//! 移到另一个顶层文件夹 (W7, step two): a sidebar drop, 移动到 or a drop on a folder card whose
//! folder is in another top-level folder than what moves. `Home::move_across` writes it there
//! and sends the original to its own 回收站; the window saves the open page first, lists again
//! and keeps a moved page open.
use crate::app::{View, Workspace};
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
        for handle in cx.windows().into_iter().filter(|w| w.window_id() != window.window_handle().window_id()) {
            if let Some(handle) = handle.downcast::<Workspace>()
                && handle.update(cx, |ws, _, _| ws.current.as_ref().is_some_and(|id| moving.contains(id))).unwrap_or(false)
            {
                self.show_toast_kind(ToastKind::Error, crate::settings::tr("请先关闭正在编辑这些文档的其他窗口，再移动", "Close the other windows editing these pages first, then move them"), cx);
                return;
            }
        }
        let open = self.current.clone().filter(|c| moving.contains(c));
        if open.is_some() {
            let (later, to) = (ids.clone(), parent.clone());
            if !self.save_before(cx, move |w, window, cx| w.move_across_now(later, to, window, cx)) { return; }
        }
        let Some(guard) = self.store.begin_file_task() else { return };
        let (mut reopen, mut failed) = (None, None);
        for id in &ids {
            match self.store.move_across(id, &parent) {
                Ok(new) => if open.as_deref() == Some(id.as_str()) { reopen = Some(new) },
                Err(e) => { failed = Some(e); break }
            }
        }
        drop(guard);
        if open.as_ref().is_some_and(|c| !self.store.has(c)) {
            self.save_task = None; self.unsaved = false; self.current = None; self.editor = None; self.editor_sub = None;
        }
        if self.folder_current.as_ref().is_some_and(|f| moving.contains(f)) { self.folder_current = None; if self.view == View::Folder { self.view = View::Default; } }
        self.entries.set(self.store.list());
        self.trash = self.store.list_trash();
        self.sort();
        self.expanded.insert(parent.clone());
        match &reopen { Some(n) => self.open(n, window, cx), None if self.current.is_none() && self.view == View::Doc => self.view = View::Default, None => {} }
        self.sync_sub_pages(cx);
        match failed {
            None => self.show_toast(crate::settings::tr("已移到另一个文件夹，原件在原文件夹的回收站里", "Moved to the other folder. The original is in its old folder's Trash."), cx),
            Some(e) => self.show_toast_kind(ToastKind::Error, &crate::localized_format!("移动失败：{}", "Could not move: {}", crate::settings::diagnostic(&e.to_string())), cx),
        }
        cx.notify();
    }
}
