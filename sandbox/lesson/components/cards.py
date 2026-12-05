"""TitleCard: the scene's heading."""

from manim import DOWN, Text, VGroup

from lesson.components._common import ColorLike, color_of, size_of
from lesson.layout import place


class TitleCard(VGroup):
    """A title, optionally with a smaller grey subtitle under it, placed in a zone.

        title = TitleCard("Eigenvectors", "directions a matrix only stretches")
        self.play(Write(self.reg("title", title)))

    Default zone "title" (the top strip); use zone="main" for an opening card. The subtitle
    makes the card taller, so in the title strip it is scaled down to fit.
    """

    def __init__(
        self,
        title: str,
        subtitle: str | None = None,
        color: ColorLike = "white",
        size: str | float = "large",
        zone: str = "title",
        align: str = "center",
    ) -> None:
        super().__init__()
        self.title = Text(title, color=color_of(color), font_size=size_of(size))
        self.add(self.title)
        self.subtitle = None
        if subtitle:
            self.subtitle = Text(subtitle, color=color_of("grey"), font_size=size_of("small"))
            self.add(self.subtitle)
            self.arrange(DOWN, buff=0.15)
        place(self, zone, align)
