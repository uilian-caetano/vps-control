"""Verify the explicit light and dark link palette against content backgrounds."""
from pathlib import Path
import unittest

ROOT=Path(__file__).resolve().parents[2]

def luminance(color):
    channels=[int(color[i:i+2],16)/255 for i in (1,3,5)]
    linear=[v/12.92 if v<=0.04045 else ((v+0.055)/1.055)**2.4 for v in channels]
    return sum(v*w for v,w in zip(linear,(.2126,.7152,.0722)))

class LinkContrast(unittest.TestCase):
    def test_palette(self):
        for name in ("sites.php","admin.php","auth_style.php"):
            css=(ROOT/"src/resources"/name).read_text(encoding="utf-8")
            for color in (("#174a78" if name=="auth_style.php" else "#125eae"),"#5b3d88","#9bd7ff","#d2c1ff"):
                self.assertIn(color,css,name)
            self.assertIn("a:visited",css,name)
        for palette,backgrounds in ((("#174a78","#125eae","#5b3d88"),("#ffffff","#eef3f8","#f1f5f9","#e2e9f1")),
                                    (("#9bd7ff","#d2c1ff"),("#101b29","#192b3e","#25384d"))):
            for foreground in palette:
                for background in backgrounds:
                    light,dark=sorted((luminance(foreground),luminance(background)),reverse=True)
                    self.assertGreaterEqual((light+0.05)/(dark+0.05),4.5,(foreground,background))

if __name__=="__main__":unittest.main()
