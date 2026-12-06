Manim Community Edition 0.22, Cairo renderer, 16:9 frame (about 14.2 x 8 scene units), dark background. Condensed from the Manim CE 0.22 docs; use nothing outside them.

Objects:
- Text: Text("label", font_size=SIZES["small"]). Short labels only; Text does not wrap.
- Formulas: MathTex(r"A\mathbf{v} = \lambda \mathbf{v}", font_size=...). Always raw strings. Split into parts with separate strings, MathTex(r"A", r"\mathbf{v}", "=", r"\lambda", r"\mathbf{v}"), when a step highlights or transforms one part; color the selected part with part.set_color(...). Since 0.20 the splitting rules changed: never rely on numeric submobject indices of an unsplit formula.
- Coordinates: axes = Axes(x_range=[xmin, xmax, step], y_range=[...], x_length=..., y_length=...); NumberPlane(x_range=..., y_range=...). Map a point with axes.c2p(x, y). Do not call add_coordinates() and do not use DecimalNumber or Integer: write numbers as Text or MathTex.
- Vectors on axes: Arrow(axes.c2p(0, 0), axes.c2p(2, 1), buff=0, color=...). Points: Dot(axes.c2p(x, y), color=...).
- Graphs: axes.plot(lambda x: x**2, x_range=[-2, 2], color=...). Put labels next to the graph with next_to, not with get_graph_label.
- Matrices: Matrix([[2, 1], [1, 3]]) or MathTex with \begin{bmatrix}...\end{bmatrix}.
- Shapes: Circle, Square, Rectangle, RoundedRectangle(corner_radius=...), Line(start, end), DashedLine, Arrow, DoubleArrow, Brace(mobject, direction=DOWN) with a separate label, SurroundingRectangle(mob, color=..., buff=0.1).
- Group objects with VGroup(...).

Layout:
- Use place(mob, zone) from the lesson library first, then next_to / align_to / arrange(direction, buff=...) for relations. Arrange a group before drawing arrows between its parts.
- Keep labels at least 0.15 away from what they label. Scale a whole group down rather than letting it overflow; never shrink text to unreadable sizes, use fewer objects instead.
- Arrowheads and labels count for the bounds: leave room around arrows.

Animations:
- Create (lines, shapes, axes), Write (text, formulas), FadeIn / FadeOut, GrowArrow (arrows), GrowFromCenter, Indicate, Circumscribe, Transform, ReplacementTransform, TransformMatchingTex (split MathTex only), TransformFromCopy, ApplyMatrix(matrix, mobject) for linear maps on a NumberPlane, LaggedStart(*anims, lag_ratio=0.2), mob.animate.shift(RIGHT).set_color(...).
- Pass run_time=... to self.play. The run_times inside one step must add up to at most the step's duration.
- Transform(a, b) keeps a as the live object; ReplacementTransform(a, b) makes b live. For registered objects always use self.replace(id, new) instead.
- Never animate the same mobject twice in one self.play call; chain changes on one .animate.
- ValueTracker with add_updater or always_redraw is allowed for a moving value; clear the updaters (mob.clear_updaters()) at the end of the step. Avoid rebuilding text in an updater.

Pitfalls:
- No 3D (ThreeDScene, ThreeDAxes), no images (ImageMobject, SVGMobject), no sounds, no Code mobject, no Typst, no OpenGL features, no camera moves (no MovingCameraScene).
- No self.wait() inside a step to fill time and nothing after the last step: self.step pads the time.
- Do not use self.clear(), self.remove() on registered objects, or animate self.mobjects.
- Colors only through COLORS["blue"] etc., font sizes only through SIZES["small"] etc.
- ManimGL syntax (ShowCreation, TexMobject, TextMobject, CONFIG dicts) does not exist in Manim CE: use Create, MathTex, Text.
