namespace Icd.Api.Dto;

public record ResultadoRankingDto(
    int Ranking,
    int DocenteId,
    string DocenteNombres,
    string DocenteApellidos,
    int MateriaId,
    string MateriaCodigo,
    string? MateriaNombre,
    int PeriodoId,
    int PeriodoAnio,
    string PeriodoTermino,
    decimal PlanificacionCurso,
    decimal ProcesoEnsenanzaAprendizaje,
    decimal EvaluacionRetroalimentacion,
    decimal GestionAulaComportamiento,
    decimal SatisfaccionEstudiante,
    decimal IndiceCualitativoIcu,
    decimal Icd,
    string VersionModelo,
    DateTime GeneradoEn);
