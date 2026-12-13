using Icd.Api.Data;
using Icd.Api.Dto;
using Microsoft.AspNetCore.Mvc;
using Microsoft.EntityFrameworkCore;

namespace Icd.Api.Controllers;

[ApiController]
[Route("api/rankings")]
public class RankingsController(IcdDbContext db) : ControllerBase
{
    /// <summary>
    /// Ranking ICD. Si no se pasa `versionModelo`, usa la corrida mas
    /// reciente del pipeline (maximo `generado_en`). Filtra opcionalmente
    /// por materia, periodo y/o docente (ej. para el historial de un
    /// profesor especifico, sin login — el proyecto es publico).
    ///
    /// El numero de "ranking" se recalcula SIEMPRE sobre el conjunto ya
    /// filtrado (1 = mejor ICD dentro de ese filtro), no se usa la columna
    /// `ranking` guardada (esa es la posicion GLOBAL de la corrida completa
    /// de TOPSIS — util para el calculo del modelo, pero confusa si se
    /// muestra tal cual al filtrar por una sola materia/periodo: antes
    /// aparecian numeros como "puesto #8" aunque solo hubiera 3 filas en
    /// pantalla).
    /// </summary>
    [HttpGet]
    public async Task<ActionResult<List<ResultadoRankingDto>>> Listar(
        [FromQuery] int? materiaId, [FromQuery] int? periodoId, [FromQuery] int? docenteId,
        [FromQuery] string? versionModelo)
    {
        var version = versionModelo ?? await db.ResultadosModelo
            .OrderByDescending(r => r.GeneradoEn)
            .Select(r => r.VersionModelo)
            .FirstOrDefaultAsync();

        if (version is null)
            return Ok(new List<ResultadoRankingDto>());

        var query = db.ResultadosModelo
            .Include(r => r.Docente)
            .Include(r => r.Materia)
            .Include(r => r.Periodo)
            .Where(r => r.VersionModelo == version);

        if (materiaId.HasValue) query = query.Where(r => r.MateriaId == materiaId);
        if (periodoId.HasValue) query = query.Where(r => r.PeriodoId == periodoId);
        if (docenteId.HasValue) query = query.Where(r => r.DocenteId == docenteId);

        var filas = await query.OrderByDescending(r => r.Icd).ToListAsync();

        var resultados = filas.Select((r, i) => new ResultadoRankingDto(
            i + 1,
            r.DocenteId, r.Docente.Nombres, r.Docente.Apellidos,
            r.MateriaId, r.Materia.Codigo, r.Materia.Nombre,
            r.PeriodoId, r.Periodo.Anio, r.Periodo.Termino,
            r.PlanificacionCurso, r.ProcesoEnsenanzaAprendizaje,
            r.EvaluacionRetroalimentacion, r.GestionAulaComportamiento,
            r.SatisfaccionEstudiante, r.IndiceCualitativoIcu,
            r.Icd, r.VersionModelo, r.GeneradoEn)).ToList();

        return Ok(resultados);
    }
}
