using System;
using Microsoft.EntityFrameworkCore.Migrations;
using Npgsql.EntityFrameworkCore.PostgreSQL.Metadata;

#nullable disable

namespace Icd.Api.Migrations
{
    /// <inheritdoc />
    public partial class InitialCreate : Migration
    {
        /// <inheritdoc />
        protected override void Up(MigrationBuilder migrationBuilder)
        {
            migrationBuilder.CreateTable(
                name: "docentes",
                columns: table => new
                {
                    id = table.Column<int>(type: "integer", nullable: false)
                        .Annotation("Npgsql:ValueGenerationStrategy", NpgsqlValueGenerationStrategy.IdentityByDefaultColumn),
                    cedula = table.Column<string>(type: "text", nullable: false),
                    nombres = table.Column<string>(type: "text", nullable: false),
                    apellidos = table.Column<string>(type: "text", nullable: false)
                },
                constraints: table =>
                {
                    table.PrimaryKey("pk_docentes", x => x.id);
                });

            migrationBuilder.CreateTable(
                name: "materias",
                columns: table => new
                {
                    id = table.Column<int>(type: "integer", nullable: false)
                        .Annotation("Npgsql:ValueGenerationStrategy", NpgsqlValueGenerationStrategy.IdentityByDefaultColumn),
                    codigo = table.Column<string>(type: "text", nullable: false),
                    nombre = table.Column<string>(type: "text", nullable: true)
                },
                constraints: table =>
                {
                    table.PrimaryKey("pk_materias", x => x.id);
                });

            migrationBuilder.CreateTable(
                name: "periodos",
                columns: table => new
                {
                    id = table.Column<int>(type: "integer", nullable: false)
                        .Annotation("Npgsql:ValueGenerationStrategy", NpgsqlValueGenerationStrategy.IdentityByDefaultColumn),
                    anio = table.Column<int>(type: "integer", nullable: false),
                    termino = table.Column<string>(type: "text", nullable: false)
                },
                constraints: table =>
                {
                    table.PrimaryKey("pk_periodos", x => x.id);
                });

            migrationBuilder.CreateTable(
                name: "cursos",
                columns: table => new
                {
                    id = table.Column<int>(type: "integer", nullable: false)
                        .Annotation("Npgsql:ValueGenerationStrategy", NpgsqlValueGenerationStrategy.IdentityByDefaultColumn),
                    materia_id = table.Column<int>(type: "integer", nullable: false),
                    periodo_id = table.Column<int>(type: "integer", nullable: false),
                    docente_id = table.Column<int>(type: "integer", nullable: false),
                    paralelo = table.Column<string>(type: "text", nullable: false),
                    evaluados = table.Column<int>(type: "integer", nullable: true),
                    promedio_oficial = table.Column<decimal>(type: "numeric", nullable: true)
                },
                constraints: table =>
                {
                    table.PrimaryKey("pk_cursos", x => x.id);
                    table.ForeignKey(
                        name: "fk_cursos_docentes_docente_id",
                        column: x => x.docente_id,
                        principalTable: "docentes",
                        principalColumn: "id",
                        onDelete: ReferentialAction.Cascade);
                    table.ForeignKey(
                        name: "fk_cursos_materias_materia_id",
                        column: x => x.materia_id,
                        principalTable: "materias",
                        principalColumn: "id",
                        onDelete: ReferentialAction.Cascade);
                    table.ForeignKey(
                        name: "fk_cursos_periodos_periodo_id",
                        column: x => x.periodo_id,
                        principalTable: "periodos",
                        principalColumn: "id",
                        onDelete: ReferentialAction.Cascade);
                });

            migrationBuilder.CreateTable(
                name: "resultados_modelo",
                columns: table => new
                {
                    id = table.Column<int>(type: "integer", nullable: false)
                        .Annotation("Npgsql:ValueGenerationStrategy", NpgsqlValueGenerationStrategy.IdentityByDefaultColumn),
                    docente_id = table.Column<int>(type: "integer", nullable: false),
                    materia_id = table.Column<int>(type: "integer", nullable: false),
                    periodo_id = table.Column<int>(type: "integer", nullable: false),
                    planificacion_curso = table.Column<decimal>(type: "numeric", nullable: false),
                    proceso_ensenanza_aprendizaje = table.Column<decimal>(type: "numeric", nullable: false),
                    evaluacion_retroalimentacion = table.Column<decimal>(type: "numeric", nullable: false),
                    gestion_aula_comportamiento = table.Column<decimal>(type: "numeric", nullable: false),
                    satisfaccion_estudiante = table.Column<decimal>(type: "numeric", nullable: false),
                    indice_cualitativo_icu = table.Column<decimal>(type: "numeric", nullable: false),
                    icd = table.Column<decimal>(type: "numeric", nullable: false),
                    ranking = table.Column<int>(type: "integer", nullable: false),
                    dist_ideal_positivo = table.Column<decimal>(type: "numeric", nullable: false),
                    dist_ideal_negativo = table.Column<decimal>(type: "numeric", nullable: false),
                    version_modelo = table.Column<string>(type: "text", nullable: false),
                    generado_en = table.Column<DateTime>(type: "timestamp with time zone", nullable: false)
                },
                constraints: table =>
                {
                    table.PrimaryKey("pk_resultados_modelo", x => x.id);
                    table.ForeignKey(
                        name: "fk_resultados_modelo_docentes_docente_id",
                        column: x => x.docente_id,
                        principalTable: "docentes",
                        principalColumn: "id",
                        onDelete: ReferentialAction.Cascade);
                    table.ForeignKey(
                        name: "fk_resultados_modelo_materias_materia_id",
                        column: x => x.materia_id,
                        principalTable: "materias",
                        principalColumn: "id",
                        onDelete: ReferentialAction.Cascade);
                    table.ForeignKey(
                        name: "fk_resultados_modelo_periodos_periodo_id",
                        column: x => x.periodo_id,
                        principalTable: "periodos",
                        principalColumn: "id",
                        onDelete: ReferentialAction.Cascade);
                });

            migrationBuilder.CreateIndex(
                name: "ix_cursos_docente_id",
                table: "cursos",
                column: "docente_id");

            migrationBuilder.CreateIndex(
                name: "ix_cursos_materia_id_periodo_id_docente_id_paralelo",
                table: "cursos",
                columns: new[] { "materia_id", "periodo_id", "docente_id", "paralelo" },
                unique: true);

            migrationBuilder.CreateIndex(
                name: "ix_cursos_periodo_id",
                table: "cursos",
                column: "periodo_id");

            migrationBuilder.CreateIndex(
                name: "ix_docentes_cedula",
                table: "docentes",
                column: "cedula",
                unique: true);

            migrationBuilder.CreateIndex(
                name: "ix_materias_codigo",
                table: "materias",
                column: "codigo",
                unique: true);

            migrationBuilder.CreateIndex(
                name: "ix_periodos_anio_termino",
                table: "periodos",
                columns: new[] { "anio", "termino" },
                unique: true);

            migrationBuilder.CreateIndex(
                name: "ix_resultados_modelo_docente_id_materia_id_periodo_id_version_",
                table: "resultados_modelo",
                columns: new[] { "docente_id", "materia_id", "periodo_id", "version_modelo" },
                unique: true);

            migrationBuilder.CreateIndex(
                name: "ix_resultados_modelo_materia_id",
                table: "resultados_modelo",
                column: "materia_id");

            migrationBuilder.CreateIndex(
                name: "ix_resultados_modelo_periodo_id",
                table: "resultados_modelo",
                column: "periodo_id");
        }

        /// <inheritdoc />
        protected override void Down(MigrationBuilder migrationBuilder)
        {
            migrationBuilder.DropTable(
                name: "cursos");

            migrationBuilder.DropTable(
                name: "resultados_modelo");

            migrationBuilder.DropTable(
                name: "docentes");

            migrationBuilder.DropTable(
                name: "materias");

            migrationBuilder.DropTable(
                name: "periodos");
        }
    }
}
