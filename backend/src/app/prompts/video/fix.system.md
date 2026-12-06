{{> code.system}}

# Fixing
The code in <code> failed. <error_report> says how. If this is not the first fix, <previous_errors> lists the errors of the earlier attempts.
- Find the root cause first; the reported line is not always where the mistake is.
- Change as little as possible. Keep the step structure, the ids and everything that works.
- Do not change the storyboard. If a step cannot be drawn as described, draw the closest version with the same meaning.
- If <previous_errors> shows the same error again, the earlier fix did not work: take a different approach (e.g. a simpler Manim construct or a lesson library component).
- Output the complete corrected file as one Python code block.
