using Icd.Api.Data;
using Icd.Api.Dto;
using Microsoft.AspNetCore.Mvc;
using Microsoft.EntityFrameworkCore;

namespace Icd.Api.Controllers;

[ApiController]
[Route("api/periodos")]
public class PeriodosController(IcdDbContext db) : ControllerBase
{
    [HttpGet]
    public async Task<ActionResult<List<PeriodoDto>>> Listar()
    {
        var periodos = await db.Periodos
            .OrderByDescending(p => p.Anio).ThenByDescending(p => p.Termino)
            .Select(p => new PeriodoDto(p.Id, p.Anio, p.Termino))
            .ToListAsync();
        return Ok(periodos);
    }
}
