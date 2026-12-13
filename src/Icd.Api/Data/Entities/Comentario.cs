namespace Icd.Api.Data.Entities;

/// <summary>
/// Un comentario (sintetico, calibrado) "mantener"/"mejorar" de un
/// estudiante, con el sentimiento ya calculado por el NLP. Vive bajo un
/// `version_modelo` igual que `ResultadoModelo` — un rerun con el mismo tag
/// reemplaza los comentarios de esa corrida.
/// </summary>
public class Comentario
{
    public int Id { get; set; }

    public int DocenteId { get; set; }
    public Docente Docente { get; set; } = null!;

    public int MateriaId { get; set; }
    public Materia Materia { get; set; } = null!;

    public int PeriodoId { get; set; }
    public Periodo Periodo { get; set; } = null!;

    public string EstudianteAnonId { get; set; } = null!;
    public string Origen { get; set; } = null!; // "mantener" | "mejorar"
    public string Texto { get; set; } = null!;

    /// <summary>Promedio de sentimiento (-1..1) de los segmentos de este comentario; null si no se pudo segmentar/clasificar.</summary>
    public decimal? SentimientoValor { get; set; }

    public string VersionModelo { get; set; } = null!;
}
