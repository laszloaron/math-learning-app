import { Button, type ButtonProps } from "@/components/ui/Button";
import { Tooltip } from "@/components/ui/Tooltip";
import { useLlmGate } from "@/features/llm/useLlmGate";

/**
 * A button that starts an LLM call (US-39). Disabled while the LLM can't be used, with the hint
 * as its tooltip. `disabledReason` adds the caller's own rule (e.g. "Read the explanation
 * first."); it wins over the LLM hint because it is the one the learner can act on here.
 */
export function LlmGatedButton({
  disabledReason,
  disabled,
  ...props
}: ButtonProps & { disabledReason?: string | null }) {
  const gate = useLlmGate();
  const reason = disabledReason || (gate.enabled ? null : gate.hint);
  return (
    <Tooltip content={reason}>
      <Button disabled={disabled || Boolean(reason)} {...props} />
    </Tooltip>
  );
}
