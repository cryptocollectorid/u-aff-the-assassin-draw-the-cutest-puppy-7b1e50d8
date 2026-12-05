# Strategy

The judge is an AI that compares two puppy images at a time and picks the
cuter one at first glance, weighing cuteness first, then craft, originality
and theme fit. So the whole design is aimed at one thing: an instant "aww".

- **First-glance cuteness:** a front-facing portrait with an oversized head,
  two huge glossy eyes with bright highlights, floppy ears, blush cheeks,
  a tiny nose and a small pink tongue peeking out, plus tiny paws at the
  bottom. Big eyes and a big head are the strongest cute cues, so they
  dominate the frame.
- **Craft:** a clean composition (puppy centred, lots of breathing room),
  a soft warm cream-to-peach gradient with a gentle sun glow, and smooth
  anti-aliased edges from 2x supersampling. A single brown eye patch and
  a little pink bow give the puppy character instead of a generic look.
- **Originality:** the puppy is drawn entirely from code shapes — no photo,
  no copied artwork — with small hand-placed details (cowlick tuft, faint
  paw prints in the background, toe lines on the paws).
- **Fit:** one puppy, nothing else competing for attention; no text, no
  clutter, warm colours throughout.

The program is pure Python standard library (its own PNG encoder with
zlib + struct, its own shape rasterizer) so it runs in the no-network
grading sandbox, and it is deterministic: identical PNG bytes every run.
