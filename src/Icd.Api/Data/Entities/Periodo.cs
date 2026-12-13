namespace Icd.Api.Data.Entities;

public class Periodo
{
    public int Id { get; set; }
    public int Anio { get; set; }
    public string Termino { get; set; } = null!;

    public List<Curso> Cursos { get; set; } = [];
    public List<ResultadoModelo> Resultados { get; set; } = [];
}
