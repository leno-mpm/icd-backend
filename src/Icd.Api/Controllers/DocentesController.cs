using Icd.Api.Data;
using Icd.Api.Data.Entities;
using Icd.Api.Dto;
using Microsoft.AspNetCore.Mvc;
using Microsoft.EntityFrameworkCore;

namespace Icd.Api.Controllers;

[ApiController]
[Route("api/docentes")]
public class DocentesController(IcdDbContext db) : ControllerBase
{
    /// <summary>Margen (en la escala 0-5) para considerar un criterio
    /// fortaleza/debilidad relativa — mismo umbral que usa el pipeline
    /// Python al armar el contexto de los comentarios (ver
    /// pipeline/sintetico/generador_comentarios.py:construir_contexto).</summary>
    private const decimal MargenCriterio = 0.5m;

    private static readonly Dictionary<string, string> NombreCriterioLegible = new()
    {
        ["Planificacion_Curso"] = "planificación del curso",
        ["Proceso_Ensenanza_Aprendizaje"] = "proceso de enseñanza-aprendizaje",
        ["Evaluacion_Retroalimentacion"] = "evaluación y retroalimentación",
        ["Gestion_Aula_Comportamiento"] = "gestión del aula y comportamiento",
        ["Satisfaccion_Estudiante"] = "satisfacción del estudiante",
    };

    [HttpGet]
    public async Task<ActionResult<List<DocenteDto>>> Listar()
    {
        var docentes = await db.Docentes
            .OrderBy(d => d.Apellidos).ThenBy(d => d.Nombres)
            .Select(d => new DocenteDto(d.Id, d.Cedula, d.Nombres, d.Apellidos))
            .ToListAsync();
        return Ok(docentes);
    }

    /// <summary>
    /// Directorio de docentes con resumen (materias, mejor ICD, cantidad
    /// de periodos, ultimo periodo) — para la vista "Buscar docente". Sin
    /// login — publico.
    /// </summary>
    [HttpGet("resumen")]
    public async Task<ActionResult<List<DocenteResumenDto>>> Resumen([FromQuery] string? versionModelo)
    {
        var version = versionModelo ?? await db.ResultadosModelo
            .OrderByDescending(r => r.GeneradoEn)
            .Select(r => r.VersionModelo)
            .FirstOrDefaultAsync();

        var resultados = version is null
            ? []
            : await db.ResultadosModelo
                .Include(r => r.Materia)
                .Include(r => r.Periodo)
                .Where(r => r.VersionModelo == version)
                .ToListAsync();

        var porDocente = resultados.GroupBy(r => r.DocenteId).ToDictionary(g => g.Key, g => g.ToList());

        var docentes = await db.Docentes.OrderBy(d => d.Apellidos).ThenBy(d => d.Nombres).ToListAsync();

        var resumen = docentes.Select(d =>
        {
            if (!porDocente.TryGetValue(d.Id, out var filas) || filas.Count == 0)
                return new DocenteResumenDto(d.Id, d.Nombres, d.Apellidos, "—", 0, 0, null);

            var materias = filas.Select(r => r.Materia.Codigo).Distinct().OrderBy(c => c);
            var mejor = filas.Max(r => r.Icd);
            var ultimo = filas
                .OrderByDescending(r => r.Periodo.Anio).ThenByDescending(r => r.Periodo.Termino)
                .First().Periodo;

            return new DocenteResumenDto(
                d.Id, d.Nombres, d.Apellidos, string.Join(", ", materias),
                (int)Math.Round(mejor * 100), filas.Count, $"{ultimo.Anio}-{ultimo.Termino}");
        }).ToList();

        return Ok(resumen);
    }

    [HttpGet("{id:int}")]
    public async Task<ActionResult<DocenteDto>> Obtener(int id)
    {
        var docente = await db.Docentes
            .Where(d => d.Id == id)
            .Select(d => new DocenteDto(d.Id, d.Cedula, d.Nombres, d.Apellidos))
            .FirstOrDefaultAsync();
        return docente is null ? NotFound() : Ok(docente);
    }

    /// <summary>
    /// Fortalezas/debilidades de un docente por (materia, periodo), a partir
    /// de los 5 criterios de `resultados_modelo`. Sin login — publico.
    /// </summary>
    [HttpGet("{id:int}/retroalimentacion")]
    public async Task<ActionResult<List<RetroalimentacionDto>>> Retroalimentacion(
        int id, [FromQuery] int? materiaId, [FromQuery] int? periodoId,
        [FromQuery] string? versionModelo)
    {
        var version = versionModelo ?? await db.ResultadosModelo
            .OrderByDescending(r => r.GeneradoEn)
            .Select(r => r.VersionModelo)
            .FirstOrDefaultAsync();

        if (version is null)
            return Ok(new List<RetroalimentacionDto>());

        var query = db.ResultadosModelo
            .Include(r => r.Materia)
            .Include(r => r.Periodo)
            .Where(r => r.DocenteId == id && r.VersionModelo == version);

        if (materiaId.HasValue) query = query.Where(r => r.MateriaId == materiaId);
        if (periodoId.HasValue) query = query.Where(r => r.PeriodoId == periodoId);

        // Mas reciente primero — el frontend usa este orden para calcular
        // el delta de ICD contra el periodo anterior de la misma materia.
        var filas = await query
            .OrderByDescending(r => r.Periodo.Anio).ThenByDescending(r => r.Periodo.Termino)
            .ToListAsync();

        // Ranking recalculado dentro de cada (materia, periodo) del propio
        // docente — no la posicion GLOBAL guardada (ver nota en
        // RankingsController.Listar, mismo razonamiento).
        var pares = filas.Select(r => (r.MateriaId, r.PeriodoId)).Distinct().ToList();
        var rankingPorPar = new Dictionary<(int, int), int>();
        foreach (var (mId, pId) in pares)
        {
            var pesoPares = await db.ResultadosModelo
                .Where(r => r.MateriaId == mId && r.PeriodoId == pId && r.VersionModelo == version)
                .OrderByDescending(r => r.Icd)
                .Select(r => r.DocenteId)
                .ToListAsync();
            rankingPorPar[(mId, pId)] = pesoPares.IndexOf(id) + 1;
        }

        var resultado = filas.Select(r =>
        {
            var criterios = new List<CriterioValorDto>
            {
                new("Planificacion_Curso", r.PlanificacionCurso),
                new("Proceso_Ensenanza_Aprendizaje", r.ProcesoEnsenanzaAprendizaje),
                new("Evaluacion_Retroalimentacion", r.EvaluacionRetroalimentacion),
                new("Gestion_Aula_Comportamiento", r.GestionAulaComportamiento),
                new("Satisfaccion_Estudiante", r.SatisfaccionEstudiante),
            };
            var promedio = criterios.Average(c => c.Valor);
            var fortalezas = criterios.Where(c => c.Valor > promedio + MargenCriterio).ToList();
            var debilidades = criterios.Where(c => c.Valor < promedio - MargenCriterio).ToList();
            var ranking = rankingPorPar[(r.MateriaId, r.PeriodoId)];

            return new RetroalimentacionDto(
                r.MateriaId, r.Materia.Codigo, r.Materia.Nombre,
                r.PeriodoId, r.Periodo.Anio, r.Periodo.Termino,
                ranking, r.Icd, criterios, fortalezas, debilidades);
        }).ToList();

        return Ok(resultado);
    }

    /// <summary>
    /// Comentarios (sinteticos, calibrados) de un docente, con el
    /// sentimiento ya calculado por el NLP. Sin login — publico.
    /// </summary>
    [HttpGet("{id:int}/comentarios")]
    public async Task<ActionResult<List<ComentarioDto>>> Comentarios(
        int id, [FromQuery] int? materiaId, [FromQuery] int? periodoId,
        [FromQuery] string? versionModelo)
    {
        var version = versionModelo ?? await db.Comentarios
            .Select(c => c.VersionModelo)
            .OrderByDescending(v => v)
            .FirstOrDefaultAsync();

        if (version is null)
            return Ok(new List<ComentarioDto>());

        var query = db.Comentarios.Where(c => c.DocenteId == id && c.VersionModelo == version);

        if (materiaId.HasValue) query = query.Where(c => c.MateriaId == materiaId);
        if (periodoId.HasValue) query = query.Where(c => c.PeriodoId == periodoId);

        var comentarios = await query
            .OrderByDescending(c => c.SentimientoValor)
            .Select(c => new ComentarioDto(c.Origen, c.Texto, c.SentimientoValor))
            .ToListAsync();

        return Ok(comentarios);
    }

    /// <summary>
    /// Insignias de perfil (logros), calculadas a partir del historial
    /// completo del docente — no inventadas ni fijas, todas salen de
    /// `resultados_modelo`/`comentarios`. Pensado para la vista "Buscar
    /// docente" (historial completo), no para una materia/periodo
    /// individual. Sin login — publico.
    /// </summary>
    [HttpGet("{id:int}/insignias")]
    public async Task<ActionResult<List<InsigniaDto>>> Insignias(int id, [FromQuery] string? versionModelo)
    {
        var version = versionModelo ?? await db.ResultadosModelo
            .OrderByDescending(r => r.GeneradoEn)
            .Select(r => r.VersionModelo)
            .FirstOrDefaultAsync();

        if (version is null)
            return Ok(new List<InsigniaDto>());

        var filas = await db.ResultadosModelo
            .Include(r => r.Materia)
            .Include(r => r.Periodo)
            .Where(r => r.DocenteId == id && r.VersionModelo == version)
            .ToListAsync();

        if (filas.Count == 0)
            return Ok(new List<InsigniaDto>());

        // Ranking de cada fila dentro de su propio (materia, periodo) —
        // mismo calculo que en Retroalimentacion.
        var pares = filas.Select(r => (r.MateriaId, r.PeriodoId)).Distinct().ToList();
        var rankingPorPar = new Dictionary<(int, int), int>();
        foreach (var (mId, pId) in pares)
        {
            var orden = await db.ResultadosModelo
                .Where(r => r.MateriaId == mId && r.PeriodoId == pId && r.VersionModelo == version)
                .OrderByDescending(r => r.Icd)
                .Select(r => r.DocenteId)
                .ToListAsync();
            rankingPorPar[(mId, pId)] = orden.IndexOf(id) + 1;
        }

        var insignias = new List<InsigniaDto>();

        foreach (var r in filas)
        {
            var ranking = rankingPorPar[(r.MateriaId, r.PeriodoId)];
            var periodo = $"{r.Periodo.Anio}-{r.Periodo.Termino}";
            if (ranking == 1)
            {
                insignias.Add(new InsigniaDto("🥇", $"Top 1 en {r.Materia.Codigo}",
                    $"Mejor ICD de la materia en {periodo}."));
            }
            else if (ranking is 2 or 3)
            {
                insignias.Add(new InsigniaDto("🏅", $"Top 3 en {r.Materia.Codigo}",
                    $"Puesto #{ranking} de la materia en {periodo}."));
            }
        }

        if (filas.Count >= 2 && filas.All(r => rankingPorPar[(r.MateriaId, r.PeriodoId)] <= 3))
        {
            insignias.Insert(0, new InsigniaDto("⭐", "Excelencia sostenida",
                $"Top 3 de su materia en los {filas.Count} periodos evaluados."));
        }

        foreach (var (criterio, nombreLegible) in NombreCriterioLegible)
        {
            var vecesFortaleza = filas.Count(r =>
            {
                var cinco = new[]
                {
                    r.PlanificacionCurso, r.ProcesoEnsenanzaAprendizaje, r.EvaluacionRetroalimentacion,
                    r.GestionAulaComportamiento, r.SatisfaccionEstudiante,
                };
                var valorCriterio = criterio switch
                {
                    "Planificacion_Curso" => r.PlanificacionCurso,
                    "Proceso_Ensenanza_Aprendizaje" => r.ProcesoEnsenanzaAprendizaje,
                    "Evaluacion_Retroalimentacion" => r.EvaluacionRetroalimentacion,
                    "Gestion_Aula_Comportamiento" => r.GestionAulaComportamiento,
                    _ => r.SatisfaccionEstudiante,
                };
                return valorCriterio > cinco.Average() + MargenCriterio;
            });

            if (filas.Count >= 2 && vecesFortaleza >= (filas.Count + 1) / 2)
            {
                insignias.Add(new InsigniaDto("🎯", "Fortaleza constante",
                    $"Destaca en {nombreLegible} en {vecesFortaleza} de {filas.Count} periodos."));
            }
        }

        var comentarios = await db.Comentarios
            .Where(c => c.DocenteId == id && c.VersionModelo == version && c.SentimientoValor != null)
            .Select(c => c.SentimientoValor!.Value)
            .ToListAsync();
        if (comentarios.Count >= 5)
        {
            var pctPositivos = comentarios.Count(v => v > 0.15m) * 100 / comentarios.Count;
            if (pctPositivos >= 70)
            {
                insignias.Add(new InsigniaDto("💬", "Alta valoración estudiantil",
                    $"{pctPositivos}% de sus comentarios son positivos."));
            }
        }

        return Ok(insignias);
    }
}
