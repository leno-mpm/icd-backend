using Icd.Api.Data.Entities;
using Microsoft.EntityFrameworkCore;

namespace Icd.Api.Data;

public class IcdDbContext(DbContextOptions<IcdDbContext> options) : DbContext(options)
{
    public DbSet<Docente> Docentes => Set<Docente>();
    public DbSet<Materia> Materias => Set<Materia>();
    public DbSet<Periodo> Periodos => Set<Periodo>();
    public DbSet<Curso> Cursos => Set<Curso>();
    public DbSet<ResultadoModelo> ResultadosModelo => Set<ResultadoModelo>();
    public DbSet<Comentario> Comentarios => Set<Comentario>();

    protected override void OnModelCreating(ModelBuilder modelBuilder)
    {
        modelBuilder.Entity<Docente>()
            .HasIndex(d => d.Cedula).IsUnique();

        modelBuilder.Entity<Materia>()
            .HasIndex(m => m.Codigo).IsUnique();

        modelBuilder.Entity<Periodo>()
            .HasIndex(p => new { p.Anio, p.Termino }).IsUnique();

        modelBuilder.Entity<Curso>()
            .HasIndex(c => new { c.MateriaId, c.PeriodoId, c.DocenteId, c.Paralelo }).IsUnique();

        modelBuilder.Entity<ResultadoModelo>()
            .HasIndex(r => new { r.DocenteId, r.MateriaId, r.PeriodoId, r.VersionModelo }).IsUnique();

        modelBuilder.Entity<Comentario>()
            .HasIndex(c => new { c.DocenteId, c.MateriaId, c.PeriodoId, c.EstudianteAnonId, c.Origen, c.VersionModelo })
            .IsUnique();
    }
}
