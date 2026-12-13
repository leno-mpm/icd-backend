namespace Icd.Api.Data.Entities;

public class Docente
{
    public int Id { get; set; }
    public string Cedula { get; set; } = null!;
    public string Nombres { get; set; } = null!;
    public string Apellidos { get; set; } = null!;

    public List<Curso> Cursos { get; set; } = [];
    public List<ResultadoModelo> Resultados { get; set; } = [];
}
