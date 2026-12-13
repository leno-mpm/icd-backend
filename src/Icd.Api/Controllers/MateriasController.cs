using Icd.Api.Data;
using Icd.Api.Dto;
using Microsoft.AspNetCore.Mvc;
using Microsoft.EntityFrameworkCore;

namespace Icd.Api.Controllers;

[ApiController]
[Route("api/materias")]
public class MateriasController(IcdDbContext db) : ControllerBase
{
    [HttpGet]
    public async Task<ActionResult<List<MateriaDto>>> Listar()
    {
        var materias = await db.Materias
            .OrderBy(m => m.Codigo)
            .Select(m => new MateriaDto(m.Id, m.Codigo, m.Nombre))
            .ToListAsync();
        return Ok(materias);
    }
}
