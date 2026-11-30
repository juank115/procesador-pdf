import { useEffect, useRef, useState } from "react";

const MAX = 600;

export function AskBar({ disabled, onAsk }: { disabled: boolean; onAsk: (q: string) => void }) {
  const [value, setValue] = useState("");
  const ref = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 160)}px`;
  }, [value]);

  const submit = () => {
    const q = value.trim();
    if (q.length < 3 || disabled) return;
    onAsk(q);
    setValue("");
  };

  return (
    <div className="askbar-wrap">
      <form className="askbar material" onSubmit={(e) => { e.preventDefault(); submit(); }}>
        <textarea
          ref={ref}
          rows={1}
          value={value}
          maxLength={MAX}
          placeholder="Pregunta sobre ventas, regiones, canales o documentos de Brío…"
          aria-label="Pregunta"
          onChange={(e) => setValue(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
              e.preventDefault();
              submit();
            }
          }}
        />
        <button className="send pressable" type="submit" disabled={disabled || value.trim().length < 3} aria-label="Enviar">
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.6"
               strokeLinecap="round" strokeLinejoin="round" aria-hidden>
            <path d="M12 19V5M5 12l7-7 7 7" />
          </svg>
        </button>
      </form>
      <p className="hint">Las cifras salen de cálculos sobre la base de ventas; el modelo solo las interpreta.</p>
    </div>
  );
}
