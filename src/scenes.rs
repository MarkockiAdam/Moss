//! 像素场景 (fork feature): the pixel worlds Moss can sit on. The meadow is the first launch's film;
//! the others are project artwork drawn by tools/scenes/scenes.py (assets/scenes/). The chosen one
//! (`Preferences::scene`) plays behind the sidebar, blurs under the schedule's sheets and plays
//! under the welcome pages; its wash keeps the sidebar's text legible over it.

use crate::onboarding::film::{self, Film};
use gpui::*;
use std::cell::RefCell;
use std::collections::HashMap;
use std::sync::{Arc, Mutex};

pub struct Scene {
    pub id: &'static str,
    pub zh: &'static str,
    pub en: &'static str,
    pub asset: &'static str,
    /// The wash over the picture in the light and the dark look: a colour of the scene's own and
    /// its share. None keeps the window's tint (the meadow, as it always was).
    pub light: Option<(u32, f32)>,
    pub dark: Option<(u32, f32)>,
}

impl Scene {
    pub fn name(&self) -> &'static str { crate::settings::tr(self.zh, self.en) }
}

const fn s(id: &'static str, zh: &'static str, en: &'static str, asset: &'static str, light: (u32, f32), dark: (u32, f32)) -> Scene {
    Scene { id, zh, en, asset, light: Some(light), dark: Some(dark) }
}

/// In the order the pickers show them; the meadow first, as the default.
pub static SCENES: [Scene; 20] = [
    Scene { id: "meadow", zh: "草地", en: "Meadow", asset: film::FILM, light: None, dark: None },
    s("sakura", "樱花山丘", "Sakura Hill", "scenes/sakura.png", (0xfdf1ea, 0.42), (0x2e2129, 0.64)),
    s("night", "星夜", "Starry Night", "scenes/night.png", (0xe4e6f4, 0.72), (0x080c24, 0.6)),
    s("shore", "日落海岸", "Sunset Shore", "scenes/shore.png", (0xfdf0e4, 0.5), (0x231d36, 0.62)),
    s("snow", "雪中小屋", "Snowy Cabin", "scenes/snow.png", (0xf3f6fc, 0.46), (0x1a2440, 0.62)),
    s("autumn", "秋林", "Autumn Wood", "scenes/autumn.png", (0xf7eedc, 0.46), (0x2a1f1c, 0.64)),
    s("dunes", "沙漠黄昏", "Desert Dusk", "scenes/dunes.png", (0xfbecd8, 0.5), (0x241d33, 0.62)),
    s("rain", "雨天书房", "Rainy Library", "scenes/rain.png", (0xf1ece6, 0.72), (0x1d1922, 0.6)),
    s("lake", "山湖", "Mountain Lake", "scenes/lake.png", (0xf4eef3, 0.46), (0x1b2133, 0.62)),
    s("lavender", "薰衣草田", "Lavender Fields", "scenes/lavender.png", (0xf8f5fb, 0.46), (0x211b30, 0.64)),
    s("zen", "锦鲤池", "Koi Pond", "scenes/zen.png", (0xeef5f0, 0.5), (0x10282a, 0.6)),
    s("aurora", "北极光", "Northern Lights", "scenes/aurora.png", (0xe8eef6, 0.74), (0x040814, 0.66)),
    // Cities: each at its best-known view.
    s("krakow", "克拉科夫", "Kraków", "scenes/krakow.png", (0xf4eef0, 0.6), (0x1e1c36, 0.62)),
    s("paris", "巴黎", "Paris", "scenes/paris.png", (0xf6eff4, 0.56), (0x1a2150, 0.62)),
    s("tokyo", "东京", "Tokyo", "scenes/tokyo.png", (0xf0eef6, 0.66), (0x0c1028, 0.62)),
    s("newyork", "纽约", "New York", "scenes/newyork.png", (0xe9ecf6, 0.74), (0x060a1c, 0.62)),
    s("sanfrancisco", "旧金山", "San Francisco", "scenes/sanfrancisco.png", (0xfbf2ea, 0.46), (0x1d2a40, 0.6)),
    s("london", "伦敦", "London", "scenes/london.png", (0xeeeef4, 0.66), (0x161c32, 0.62)),
    s("rome", "罗马", "Rome", "scenes/rome.png", (0xfbf0ea, 0.52), (0x2a1c2a, 0.6)),
    s("barcelona", "巴塞罗那", "Barcelona", "scenes/barcelona.png", (0xf6f4ee, 0.5), (0x1e3046, 0.62)),
];

/// The scene called `id`; the meadow for an empty or unknown one.
pub fn by_id(id: &str) -> &'static Scene { SCENES.iter().find(|s| s.id == id).unwrap_or(&SCENES[0]) }

/// The chosen scene.
pub fn current() -> &'static Scene { by_id(&crate::settings::prefs().scene) }

/// The value `Preferences::scene` keeps for `s`: empty for the meadow, the default.
pub fn pref_value(s: &Scene) -> String { if s.id == SCENES[0].id { String::new() } else { s.id.into() } }

/// One scene's film decoded at a time (some 4–9 MB of frames): asking for another lets the last go.
static FILM: Mutex<Option<(&'static str, Option<Arc<Film>>)>> = Mutex::new(None);

pub fn film(s: &'static Scene) -> Option<Arc<Film>> {
    let mut f = FILM.lock().unwrap_or_else(|e| e.into_inner());
    if let Some((id, film)) = f.as_ref() && *id == s.id { return film.clone() }
    let film = film::decode_asset(s.asset, None).map(Arc::new);
    *f = Some((s.id, film.clone()));
    film
}

thread_local! {
    /// The pickers' pictures: each scene's first frame, a texel per dot, made once.
    static THUMBS: RefCell<HashMap<&'static str, Option<Arc<RenderImage>>>> = RefCell::new(HashMap::new());
}

/// `s`'s first frame as an image, for a picker's tile.
pub fn thumb(s: &'static Scene) -> Option<Arc<RenderImage>> {
    THUMBS.with(|t| t.borrow_mut().entry(s.id).or_insert_with(|| {
        let f = film::decode_asset(s.asset, Some(1))?;
        let bgra: Vec<[u8; 4]> = f.colors.iter().map(|&c| { let c = Rgba::from(c); [(c.b * 255.) as u8, (c.g * 255.) as u8, (c.r * 255.) as u8, 255] }).collect();
        let buf: Vec<u8> = f.frames[0].iter().flat_map(|&i| bgra[(i as usize).min(bgra.len() - 1)]).collect();
        let img = image::RgbaImage::from_raw(film::FILM_W as u32, film::FILM_H as u32, buf)?;
        Some(Arc::new(RenderImage::new(vec![image::Frame::new(img)])))
    }).clone())
}

/// The wash over `s` in the current look, or None for the window's own tint.
pub fn wash(s: &Scene) -> Option<Hsla> {
    let (c, a) = if crate::theme::dark() { s.dark } else { s.light }?;
    Some(Hsla::from(rgb(c)).opacity(a))
}

#[cfg(test)]
mod tests {
    // not `super::*`: that brings gpui's `test` attribute, which would stand in for the built-in one
    use super::{SCENES, by_id, film, pref_value};
    use crate::onboarding::film::Film;

    #[test]
    fn every_scene_decodes_as_a_film() {
        for s in &SCENES {
            let f = film::decode_asset(s.asset, None).unwrap_or_else(|| panic!("{} does not decode", s.id));
            assert_eq!(f.colors.len(), 16, "{}", s.id);
            assert!(f.frames.len() >= 2, "{}", s.id);
            assert!(f.frames.iter().all(|fr| fr.len() == film::FILM_W * film::FILM_H && fr.iter().all(|&i| i < 16)), "{}", s.id);
            assert_eq!(f.looped, s.id != "meadow", "{}", s.id);
        }
    }

    #[test]
    fn unknown_scenes_are_the_meadow() {
        assert_eq!(by_id("").id, "meadow");
        assert_eq!(by_id("no-such-scene").id, "meadow");
        assert_eq!(by_id("aurora").id, "aurora");
        assert_eq!(pref_value(by_id("meadow")), "");
        let ids: std::collections::HashSet<_> = SCENES.iter().map(|s| s.id).collect();
        assert_eq!(ids.len(), SCENES.len());
    }

    #[test]
    fn films_loop_or_swing() {
        let f = |looped, n| Film { frames: vec![vec![]; n], colors: vec![], looped };
        assert_eq!((0..6).map(|k| film::frame_index(&f(true, 3), k)).collect::<Vec<_>>(), [0, 1, 2, 0, 1, 2]);
        assert_eq!((0..6).map(|k| film::frame_index(&f(false, 3), k)).collect::<Vec<_>>(), [0, 1, 2, 1, 0, 1]);
    }
}
