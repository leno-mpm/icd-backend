namespace Icd.Api.Data.Entities;

public class Materia
{
    public int Id { get; set; }
    public string Codigo { get; set; } = null!;
    public string? Nombre { get; set; }

    public List<Curso> Cursos { get; set; } = [];
    public List<ResultadoModelo> Resultados { get; set; } = [];
}
