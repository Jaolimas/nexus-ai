import { Input } from "@/components/ui/field";

export const BUDGET_ERROR =
  "O limite de gasto deve ficar entre US$ 0,50 e US$ 20,00.";

export const validBudget = (value: string) =>
  Number(value) >= 0.5 && Number(value) <= 20;

export function BudgetField({
  value,
  onChange,
}: {
  value: string;
  onChange: (value: string) => void;
}) {
  return (
    <div>
      <label htmlFor="budget" className="mt-5 mb-1.5 block font-medium">
        Limite de gasto com IA (US$)
      </label>
      <Input
        id="budget"
        type="number"
        inputMode="decimal"
        min="0.50"
        max="20"
        step="0.10"
        value={value}
        onChange={(event) => onChange(event.target.value)}
        aria-describedby="budget-help"
        className="max-w-40"
      />
      <p id="budget-help" className="mt-1.5 max-w-[65ch] text-sm text-muted">
        Ao atingir o limite, a missão para e você decide se continua. Tarefas
        simultâneas podem passar um pouco dele.
      </p>
    </div>
  );
}
