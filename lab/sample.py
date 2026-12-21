from io import BytesIO
from PIL import Image, ImageDraw, ImageFont


class Sample:
    index = 0
    playing = False
    titles = ["Tidal", "Highland", "Afterglow"]
    colors = ["#1c7779", "#61559c", "#ac5044"]

    def press(self, key):
        if key in ("left", "right", "up", "down") and not self.playing:
            self.index = (self.index + (1 if key in ("right", "down") else -1)) % 3
        elif key in ("select", "play"):
            self.playing = not self.playing
        elif key in ("back", "home"):
            self.playing = False
            if key == "home":
                self.index = 0
        return self.titles[self.index]

    def frame(self):
        im = Image.new("RGB", (1280, 720), "#121a28")
        d = ImageDraw.Draw(im)
        def label(x, y, s, size):
            d.text((x, y), s, fill="white", font=ImageFont.load_default(size=size))
        label(78, 65, "STILL   /   SAMPLE TV", 24)
        label(78, 140, "Now playing" if self.playing else "Choose a film", 52)
        for i, title in enumerate(self.titles):
            if self.playing and i != self.index:
                continue
            x = 80 if self.playing else 80 + i * 380
            w = 1120 if self.playing else 354
            d.rectangle((x, 245, x+w, 545), self.colors[i])
            a = x + [230, 120, 190][i]
            d.ellipse((a-67, 285, a+67, 419), fill=["#acf2de","#ffcab4","#ffe2a2"][i])
            d.polygon([(x,400+i*23),(x+w*.35,355+i*22),(x+w*.7,448-i*35),(x+w,380),(x+w,545),(x,545)],fill="#263046")
            d.polygon([(x,445),(x+w*.7,390+i*21),(x+w,465),(x+w,545),(x,545)],fill="#171f30")
            label(x+26, 473, title, 37)
            if i == self.index:
                d.rectangle((x-6,239,x+w+6,551), outline="#96ffca", width=6)
        label(80, 615, "Back to browse" if self.playing else "Left / Right to browse     OK to play", 23)
        out = BytesIO()
        im.save(out, "JPEG", quality=90)
        return out.getvalue()
