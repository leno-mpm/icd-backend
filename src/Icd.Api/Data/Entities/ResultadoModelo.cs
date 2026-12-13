namespace Icd.Api.Data.Entities;

/// <summary>
/// Salida final del pipeline (ICU + 5 criterios + TOPSIS) por
/// (docente, materia, periodo) — agrega todos los paralelos de ese grupo.
/// Equivale a una fila de ranking_ICD_TOPSIS__{tag}.csv.
/// </summary>
public class ResultadoModelo
{
    public int Id { get; set; }

    public int DocenteId { get; set; }
    public Docente Docente { get; set; } = null!;

    public int MateriaId { get; set; }
    public Materia Materia { get; set; } = null!;

    public int PeriodoId { get; set; }
    public Periodo Periodo { get; set; } = null!;

    public decimal PlanificacionCurso { get; set; }
    public decimal ProcesoEnsenanzaAprendizaje { get; set; }
    public decimal EvaluacionRetroalimentacion { get; set; }
    public decimal GestionAulaComportamiento { get; set; }
    public decimal SatisfaccionEstudiante { get; set; }
    public decimal IndiceCualitativoIcu { get; set; }

    public decimal Icd { get; set; }
    public int Ranking { get; set; }
    public decimal DistIdealPositivo { get; set; }
    public decimal DistIdealNegativo { get; set; }

    /// <summary>Tag de la corrida del pipeline que generó esta fila (ej. "validacion", "completo-2026-12-09").</summary>
    public string VersionModelo { get; set; } = null!;
    public DateTime GeneradoEn { get; set; } = DateTime.UtcNow;
}
