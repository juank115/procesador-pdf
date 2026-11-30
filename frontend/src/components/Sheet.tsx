import { motion, useDragControls, type PanInfo } from "motion/react";
import { useEffect, type ReactNode } from "react";

/** Proyección de momentum (Designing Fluid Interfaces, WWDC 2018). */
function project(velocity: number, decelerationRate = 0.998): number {
  return ((velocity / 1000) * decelerationRate) / (1 - decelerationRate);
}

interface Props {
  title: string;
  onClose: () => void;
  children: ReactNode;
  toolbar?: ReactNode;
}

/**
 * Hoja inferior arrastrable: sigue al dedo 1:1 desde el asa, hereda la velocidad al soltar,
 * proyecta el momentum para decidir si se cierra y opone resistencia (rubber-band) hacia arriba.
 */
export function Sheet({ title, onClose, children, toolbar }: Props) {
  const controls = useDragControls();

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    const prev = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      window.removeEventListener("keydown", onKey);
      document.body.style.overflow = prev;
    };
  }, [onClose]);

  const onDragEnd = (_: PointerEvent, info: PanInfo) => {
    const projected = info.offset.y + project(info.velocity.y);
    if (projected > window.innerHeight * 0.3) onClose();
  };

  return (
    <>
      <motion.div
        className="scrim"
        initial={{ opacity: 0 }}
        animate={{ opacity: 1 }}
        exit={{ opacity: 0 }}
        onClick={onClose}
      />
      <motion.section
        className="sheet material"
        role="dialog"
        aria-modal="true"
        aria-label={title}
        initial={{ y: "100%" }}
        animate={{ y: 0 }}
        exit={{ y: "100%" }}
        transition={{ type: "spring", bounce: 0, duration: 0.4 }}
        drag="y"
        dragControls={controls}
        dragListener={false}
        dragConstraints={{ top: 0, bottom: 0 }}
        dragElastic={{ top: 0.04, bottom: 0.9 }}
        dragTransition={{ bounceStiffness: 400, bounceDamping: 36 }}
        onDragEnd={onDragEnd}
      >
        <div className="sheet-grabber" onPointerDown={(e) => controls.start(e)} aria-hidden>
          <span />
        </div>
        <header className="sheet-head" onPointerDown={(e) => controls.start(e)}>
          <h2>{title}</h2>
          <button className="close pressable" onClick={onClose} aria-label="Cerrar">✕</button>
        </header>
        {toolbar}
        <div className="sheet-body">{children}</div>
      </motion.section>
    </>
  );
}
