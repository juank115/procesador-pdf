export interface Hecho {
  texto: string;
  fuentes: string[];
}

export interface Hipotesis {
  texto: string;
  evidencia_a_favor: string[];
  evidencia_en_contra: string[];
  fuentes: string[];
}

export interface Contradiccion {
  descripcion: string;
  fuentes: string[];
}

export interface Respuesta {
  resumen: string;
  hechos: Hecho[];
  hipotesis: Hipotesis[];
  informacion_insuficiente: string[];
  contradicciones: Contradiccion[];
  nivel_confianza: "alto" | "medio" | "bajo";
}

export interface Evidencia {
  id: string;
  tipo: "calculo" | "documento" | "calidad";
  titulo: string;
  contenido: Record<string, unknown>;
  citada: boolean;
}

export interface Verificacion {
  numeros_revisados: number;
  numeros_no_verificados: string[];
  fuentes_invalidas: string[];
  aprobada: boolean;
}

export interface AskResponse {
  pregunta: string;
  respuesta: Respuesta;
  evidencia: Evidencia[];
  verificacion: Verificacion;
  traza: { herramienta: string; ok: boolean; error?: string }[];
  modelo: string | null;
  uso: { llamadas_llm: number; tokens_entrada: number; tokens_salida: number; costo_usd: number };
  duracion_ms: number;
}

export interface Health {
  status: string;
  llm_configurado: boolean;
  modelo: string;
  registros_ventas: number;
  fragmentos_documentos: number;
}

export interface DataQualityIssue {
  problema: string;
  filas_afectadas: number;
  tratamiento: string;
  impacta_resultados: boolean;
}

export interface Sources {
  datos: { fecha_min: string; fecha_max: string; registros: number; trimestres: string[];
           valores: Record<string, string[]> };
  documentos: { archivo: string; fragmentos: number }[];
  errores_documentos: string[];
  calidad_datos: { filas_originales: number; filas_validas: number; filas_excluidas: number;
                   problemas: DataQualityIssue[] };
}

export type Turn =
  | { id: string; pregunta: string; estado: "cargando" }
  | { id: string; pregunta: string; estado: "listo"; data: AskResponse }
  | { id: string; pregunta: string; estado: "error"; error: string };
