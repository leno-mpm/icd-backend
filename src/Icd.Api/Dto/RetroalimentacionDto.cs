namespace Icd.Api.Dto;

public record RetroalimentacionDto(
    int MateriaId,
    string MateriaCodigo,
    string? MateriaNombre,
    int PeriodoId,
    int PeriodoAnio,
    string PeriodoTermino,
    int Ranking,
    decimal Icd,
    List<CriterioValorDto> Criterios,
    List<CriterioValorDto> Fortalezas,
    List<CriterioValorDto> Debilidades);
