/** Coluna que o importador cria com o nome do arquivo quando não há metadados. */
const DO_IMPORTADOR = "source";

/** Nome de variável para ler: sem sublinhado, e "documento" para a coluna do importador. */
export const nomeDaVariavel = (nome) => (nome === DO_IMPORTADOR ? "documento" : nome.replaceAll("_", " "));

/** Variável de um arquivo da saída: a que o servidor diz ou a que está no nome dele. */
export const variavelDoArquivo = (ficha, nome) => (ficha.variavel ? ficha.variavel.replaceAll("_", " ") : nomeDaVariavel(nome));
