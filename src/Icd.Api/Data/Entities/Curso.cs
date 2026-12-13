namespace Icd.Api.Data.Entities;

/// <summary>
/// Un paralelo real dictado por un docente, de una materia, en un periodo.
/// 1 fila por lo que SAAC muestra como "Detalle" (ver pipeline/scraper).
/// </summary>
public class Curso
{
    public int Id { get; set; }

    public int MateriaId { get; set; }
    public Materia Materia { get; set; } = null!;

    public int PeriodoId { get; set; }
    public Periodo Periodo { get; set; } = null!;

    public int DocenteId { get; set; }
    public Docente Docente { get; set; } = null!;

    public string Paralelo { get; set; } = null!;
    public int? Evaluados { get; set; }
    public decimal? PromedioOficial { get; set; }
}
