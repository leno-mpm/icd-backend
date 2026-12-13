using Microsoft.EntityFrameworkCore.Migrations;
using Npgsql.EntityFrameworkCore.PostgreSQL.Metadata;

#nullable disable

namespace Icd.Api.Migrations
{
    /// <inheritdoc />
    public partial class AddComentarios : Migration
    {
        /// <inheritdoc />
        protected override void Up(MigrationBuilder migrationBuilder)
        {
            migrationBuilder.CreateTable(
                name: "comentarios",
                columns: table => new
                {
                    id = table.Column<int>(type: "integer", nullable: false)
                        .Annotation("Npgsql:ValueGenerationStrategy", NpgsqlValueGenerationStrategy.IdentityByDefaultColumn),
                    docente_id = table.Column<int>(type: "integer", nullable: false),
                    materia_id = table.Column<int>(type: "integer", nullable: false),
                    periodo_id = table.Column<int>(type: "integer", nullable: false),
                    estudiante_anon_id = table.Column<string>(type: "text", nullable: false),
                    origen = table.Column<string>(type: "text", nullable: false),
                    texto = table.Column<string>(type: "text", nullable: false),
                    sentimiento_valor = table.Column<decimal>(type: "numeric", nullable: true),
                    version_modelo = table.Column<string>(type: "text", nullable: false)
                },
                constraints: table =>
                {
                    table.PrimaryKey("pk_comentarios", x => x.id);
                    table.ForeignKey(
                        name: "fk_comentarios_docentes_docente_id",
                        column: x => x.docente_id,
                        principalTable: "docentes",
                        principalColumn: "id",
                        onDelete: ReferentialAction.Cascade);
                    table.ForeignKey(
                        name: "fk_comentarios_materias_materia_id",
                        column: x => x.materia_id,
                        principalTable: "materias",
                        principalColumn: "id",
                        onDelete: ReferentialAction.Cascade);
                    table.ForeignKey(
                        name: "fk_comentarios_periodos_periodo_id",
                        column: x => x.periodo_id,
                        principalTable: "periodos",
                        principalColumn: "id",
                        onDelete: ReferentialAction.Cascade);
                });

            migrationBuilder.CreateIndex(
                name: "ix_comentarios_docente_id_materia_id_periodo_id_estudiante_ano",
                table: "comentarios",
                columns: new[] { "docente_id", "materia_id", "periodo_id", "estudiante_anon_id", "origen", "version_modelo" },
                unique: true);

            migrationBuilder.CreateIndex(
                name: "ix_comentarios_materia_id",
                table: "comentarios",
                column: "materia_id");

            migrationBuilder.CreateIndex(
                name: "ix_comentarios_periodo_id",
                table: "comentarios",
                column: "periodo_id");
        }

        /// <inheritdoc />
        protected override void Down(MigrationBuilder migrationBuilder)
        {
            migrationBuilder.DropTable(
                name: "comentarios");
        }
    }
}
