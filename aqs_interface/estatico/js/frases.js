const DANIFICADO = /^O arquivo .+? está danificado\. (?=(\S+))/;
const COPIA_PERDIDA = /^A cópia de (\S+) que a preparação usou/;
const NOME_DA_LISTA = { "stopwords.txt": "das palavras tiradas", "synonyms.csv": "dos sinônimos" };

/** O que vale de uma tarefa com vários passos que parou. É a frase do servidor. */
export const O_QUE_VALE = "Vale o que já terminou. O resto precisa rodar de novo.";

/** A frase do servidor sem o nome do arquivo, que só serve a quem programa. */
export function semNomeDeArquivo(frase) {
  return String(frase)
    .replace(DANIFICADO, (_, pedido) => `Um arquivo ${pedido === "Prepare" ? "da preparação" : "do resultado"} está danificado. `)
    .replace(COPIA_PERDIDA, (_, arquivo) => `A cópia ${NOME_DA_LISTA[arquivo] ?? "das expressões"} que a preparação usou`);
}
