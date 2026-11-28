//! 移到另一个顶层文件夹 (W7, step two; docs/design/workspaces.md): a page or a folder with all it
//! holds is written into another library, its pictures and attachments copied into that library's
//! `.assets/`, its star, pin and times carried over. The original then goes to its own library's
//! 回收站 (`Home::move_across`), from where it can come back.
use super::*;

impl Store {
    /// Writes `id` (a folder: with everything in it) into folder `parent` of `to`: each id it
    /// copied → its copy's. Nothing is left in `to` when it fails.
    pub fn copy_across(&self, to: &mut Store, id: &str, parent: Option<&str>) -> Result<HashMap<String, String>> {
        let new = self.copy_one(to, id, parent)?;
        let mut ids = HashMap::from([(id.to_string(), new.clone())]);
        if self.index[id].folder.is_some() && let Err(e) = self.copy_children(to, id, &new, &mut ids) {
            let (_, _) = to.delete_many(&to.subtree_items(&new));
            return Err(e);
        }
        Ok(ids)
    }

    fn copy_children(&self, to: &mut Store, id: &str, new: &str, ids: &mut HashMap<String, String>) -> Result<()> {
        let mut kids: Vec<(&String, &Meta)> = self.index.iter().filter(|(k, m)| m.parent.as_deref() == Some(id) && self.index_has(k)).collect();
        kids.sort_by(|a, b| (a.1.place(), a.0).cmp(&(b.1.place(), b.0)));
        for (k, m) in kids {
            let made = self.copy_one(to, k, Some(new))?;
            ids.insert(k.clone(), made.clone());
            if m.folder.is_some() { self.copy_children(to, k, &made, ids)?; }
        }
        Ok(())
    }

    /// @ mentions of a page in `ids` (its id → the id it has now) point to it again, in every page
    /// here but those in `ids` (they are going away). How many pages were written. A mention of a
    /// page in another top-level folder is kept by its id, so it still finds it there.
    pub fn retarget_mentions(&mut self, ids: &HashMap<String, String>) -> usize {
        let pages: Vec<String> = self.index.iter()
            .filter(|(k, m)| m.folder.is_none() && !m.local() && m.kind == DocKind::Doc && !m.markdown && !ids.contains_key(*k)
                && self.parsed_now(k).is_none_or(|p| p.links.iter().any(|l| ids.contains_key(&l.target))))
            .map(|(k, _)| k.clone()).filter(|k| self.index_has(k)).collect();
        let Ok(_lock) = self.begin_write() else { return 0 };
        let mut n = 0;
        for id in pages {
            let Ok(mut doc) = self.load(&id) else { continue };
            let mut changed = false;
            layout::each_inline(&mut doc, &mut |i| if let Some(l) = i.doc_link().cloned() && let Some(new) = ids.get(&l.id) {
                *i = docxml::to_inline(crate::model::InlineKind::DocLink(crate::model::InlineDocLink { id: new.clone(), title: l.title }));
                changed = true;
            });
            if !changed { continue; }
            // Written as `relocate` writes links: the page keeps its time, as nobody edited it.
            let (path, out) = (self.path(&id), self.serialize_doc(&id, &doc, None));
            match write_atomic_then(&path, out.as_bytes(), true) {
                Ok(()) => { self.loaded.borrow_mut().insert(id.clone(), out); self.parsed.remove(&id); n += 1; }
                Err(e) => self.warnings.push(format!("未能更新文档中的链接（{}）：{e}", self.index[&id].rel)),
            }
        }
        n
    }

    /// What `list` read in `id`, if its file is still as it was then.
    fn parsed_now(&self, id: &str) -> Option<&Parsed> {
        let (t, len, p) = self.parsed.get(id)?;
        let md = crate::vfs::metadata(self.path(id)).ok()?;
        (md.modified().ok()? == *t && md.len() == *len).then_some(p)
    }

    /// One page, or an empty folder, in `to`.
    fn copy_one(&self, to: &mut Store, id: &str, parent: Option<&str>) -> Result<String> {
        let m = self.index.get(id).filter(|_| self.index_has(id)).ok_or_else(|| anyhow::anyhow!("文档或文件夹不存在"))?.clone();
        anyhow::ensure!(!m.local(), "本机文件不能移到别的文件夹");
        let name = base_name(&m.rel);
        let new = if m.folder.is_some() {
            let title = m.folder.clone().filter(|t| !t.is_empty()).unwrap_or_else(|| name.to_string());
            to.create_folder(&title, parent)?
        } else if m.kind.is_doc() {
            let mut doc = self.load(id)?;
            let file = self.path(id);
            self.carry_assets(to, &mut doc, file.parent());
            if m.markdown { to.create_markdown_in(&doc, &self.front_matter_of(id), parent)? } else { to.create_from_in(&doc, parent)? }
        } else {
            to.copy_file_in(&self.path(id), m.kind, stem_of(name), parent)?
        };
        let _ = to.update_meta(&new, |n| {
            n.created = m.created; n.modified = m.modified.max(m.created); n.starred = m.starred; n.pinned = m.pinned;
            n.width = m.width; n.color = m.color.clone(); n.event = m.event.clone(); n.catalogue_closed = m.catalogue_closed;
            n.reading = m.reading; n.refs_hidden = m.refs_hidden; n.info = m.info;
        });
        Ok(new)
    }

    /// The pictures and attachments `doc` keeps in this library's images folder, copied into `to`'s
    /// (the same path inside it), the document pointing there; a file elsewhere stays where it is.
    fn carry_assets(&self, to: &Store, doc: &mut Document, dir: Option<&Path>) {
        let (mine, theirs) = (Store::assets_in(&self.top_dir), Store::assets_in(&to.top_dir));
        doc.map_sources(|src| {
            let found = image_path_in(&self.top_dir, src).filter(|p| p.fs_exists())
                .or_else(|| dir.map(|d| crate::paths::resolve(src, d)).filter(|p| !src.contains(':') && p.fs_exists()))?;
            let rest = found.strip_prefix(&mine).ok()?;
            let dest = theirs.join(rest);
            if !dest.fs_exists() {
                if let Some(up) = dest.parent() { crate::vfs::create_dir_all(up).ok()?; }
                if found.fs_is_dir() { copy_dir(&found, &dest).ok()?; } else { crate::vfs::copy(&found, &dest).ok()?; }
            }
            Some(dest.to_string_lossy().into_owned())
        });
    }

    /// A 画板 or 数据表 file copied into folder `parent`, named `title`.
    fn copy_file_in(&mut self, from: &Path, kind: DocKind, title: &str, parent: Option<&str>) -> Result<String> {
        anyhow::ensure!(!self.flat, "旧格式的文档库不能放入画板或数据表");
        let id = uuid::Uuid::new_v4().to_string();
        let lock = self.begin_write()?;
        self.validate_folder(None, parent)?;
        let t = now();
        let dir = self.folder_rel(parent);
        let rel = join_rel(&dir, &self.free_name(&dir, &file_name_for(title), Some(kind.ext(false)), None));
        self.index.insert(id.clone(), Meta { created: t, modified: t, opened: t, rel, ..Default::default() });
        derive_tree(&mut self.index);
        if let Err(e) = crate::vfs::copy(from, self.path(&id)).map_err(anyhow::Error::from).and_then(|_| self.save_index()) { self.index.remove(&id); return Err(e); }
        self.record_file_change(&id, None);
        drop(lock);
        self.place_new(&id, parent)?;
        Ok(id)
    }

    /// `id` and everything under it, as `delete_many` takes a folder: each with `id` as the page
    /// whose deletion takes it along.
    pub fn subtree_items(&self, id: &str) -> Vec<(String, Option<String>)> {
        let mut out = vec![(id.to_string(), None)];
        let mut i = 0;
        while i < out.len() {
            let p = out[i].0.clone();
            out.extend(self.index.iter().filter(|(_, m)| m.parent.as_deref() == Some(p.as_str())).map(|(k, _)| (k.clone(), Some(id.to_string()))));
            i += 1;
        }
        out
    }
}

/// A folder of attachments copied whole.
fn copy_dir(from: &Path, to: &Path) -> std::io::Result<()> {
    crate::vfs::create_dir_all(to)?;
    for e in crate::vfs::read_dir(from)?.flatten() {
        let (src, dst) = (e.path(), to.join(e.file_name()));
        if src.fs_is_dir() { copy_dir(&src, &dst)?; } else { crate::vfs::copy(&src, &dst)?; }
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::model::{Block, BlockKind, RichText};

    fn lib(name: &str) -> Store {
        let dir = crate::vfs::temp_dir().join(format!("fdl-across-{name}-{}", uuid::Uuid::new_v4()));
        crate::vfs::create_dir_all(&dir).unwrap();
        Store::open_top_folder(&dir).unwrap()
    }

    #[test]
    fn a_folder_goes_across_with_its_pages_and_pictures() {
        let (mut a, mut b) = (lib("a"), lib("b"));
        let folder = a.create_folder("Course", None).unwrap();
        let assets = Store::assets_in(a.top_dir());
        crate::vfs::create_dir_all(&assets).unwrap();
        crate::vfs::write(assets.join("p.png"), b"png").unwrap();
        let image = Block::new(BlockKind::Image { src_kind: "src".into(), src: assets.join("p.png").to_string_lossy().into_owned(), width: None, height: None, caption: None, crop: None }, RichText::default());
        let page = a.create_from_in(&Document { title: RichText::plain("Notes"), blocks: vec![image], ..Default::default() }, Some(&folder)).unwrap();
        a.set_starred(&page, true).unwrap();
        let md = a.create_markdown_in(&Document { title: RichText::plain("Plain"), blocks: vec![Block::text("hi")], ..Default::default() }, "", Some(&folder)).unwrap();
        let _ = a.list();
        let dest = b.create_folder("Inbox", None).unwrap();

        let new = a.copy_across(&mut b, &folder, Some(&dest)).unwrap()[&folder].clone();
        let listed = b.list();
        let inside: Vec<&Entry> = listed.iter().filter(|e| e.meta.parent.as_deref() == Some(new.as_str())).collect();
        assert_eq!(inside.len(), 2);
        let notes = inside.iter().find(|e| e.title == "Notes").unwrap();
        assert!(notes.meta.starred > 0);
        assert!(inside.iter().any(|e| e.title == "Plain" && e.meta.markdown));
        // The picture is in b's images folder, and the page finds it there.
        assert!(Store::assets_in(b.top_dir()).join("p.png").fs_is_file());
        let srcs = b.load(&notes.id).unwrap().asset_sources();
        assert_eq!(srcs.iter().map(|s| image_path_in(b.top_dir(), s)).collect::<Vec<_>>(), [Some(Store::assets_in(b.top_dir()).join("p.png"))]);
        // The original is untouched until the caller sends it to the 回收站.
        assert!(a.has(&page) && a.has(&md));
        let items = a.subtree_items(&folder);
        assert_eq!(items.len(), 3);
        a.delete_many(&items).1.unwrap();
        assert!(!a.list().iter().any(|e| e.id == page));
    }
}
