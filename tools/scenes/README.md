# Pixel scenes

`scenes.py` draws Moss's pixel scenes (everything in `assets/scenes/`) in code. The meadow, the first-launch film, is the exception: it comes from `tools/onboarding/intro.py` (see `assets/onboarding/README.md`). These scenes are project artwork, with no third-party sources.

```sh
python3 tools/scenes/scenes.py assets/scenes                       # every scene
python3 tools/scenes/scenes.py assets/scenes --only night --preview /tmp/scenes   # one, with a GIF and a 2× still to look at
```

- **Format.** Each scene uses the film format the meadow uses: 400 × 225 pixels, 16 colours, 12 frames a second.
  - Row 0 holds the palette as RGB bytes 0–47, then the play mode at byte 48: 0 plays back and forth, 1 loops.
  - Each frame follows as palette index × 17, XORed with the frame before it.
- **Drawing.** Each scene is one function. Its 16 colours are picked by hand, and skies use ordered (Bayer 8 × 8) dithering between neighbouring colours. Silhouettes are layered in two or three depths, then details are placed by hand.
- **Cities.** Kraków, Paris, Tokyo, New York, San Francisco, London, Rome and Barcelona each show their best-known view: the Main Square, the Eiffel Tower, Tokyo Tower with Fuji, Manhattan past the Brooklyn Bridge, the Golden Gate in fog, Westminster with the London Eye turning, the Colosseum at sunset, the Sagrada Família from Park Güell. Parts that sit in front of moving things (the Golden Gate's near tower over the fog) are drawn on a `layer()` and laid over each frame with `over()`.
- **Motion.** The motion loops: 48 frames (4 s), or 96 for the koi. Falling things go through stacked tiles, so the loop has no seam.
- **Tools.** The script needs only Pillow and is deterministic, so a rerun gives the same files.
- **In the app.** `src/scenes.rs` lists the scenes, their names and the wash each one puts over the sidebar. Add a new scene in both places.
