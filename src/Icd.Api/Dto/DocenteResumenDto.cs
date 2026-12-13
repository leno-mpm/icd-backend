namespace Icd.Api.Dto;

public record DocenteResumenDto(
    int Id,
    string Nombres,
    string Apellidos,
    string Materias,
    int MejorIcd,
    int Periodos,
    string? UltimoPeriodo);
