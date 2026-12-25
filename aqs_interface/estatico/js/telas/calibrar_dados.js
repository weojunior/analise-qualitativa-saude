import { pedir, rota } from "../api.js";

export const LISTAS = ["stopwords", "sinonimos", "expressoes"];
/** Como cada lista se chama dentro de uma frase. */
export const NOME_NA_FRASE = { stopwords: "a lista de palavras tiradas", sinonimos: "a lista de sinônimos", expressoes: "a lista de expressões" };
const CAMPOS = { stopwords: ["palavra"], sinonimos: ["variante", "canonico"], expressoes: ["expressao", "forma"] };
const chaveDe = (lista, item) => CAMPOS[lista].map((c) => item[c] ?? "").join("\t");

/** Onde está agora o item que a pessoa viu, ou -1. As posições andam quando o servidor tira um repetido. */
export function acharItem(lista, itens, visto) {
  const chave = chaveDe(lista, visto);
  return itens.findIndex((i) => chaveDe(lista, i) === chave);
}

/**
 * As três listas da rodada na memória. `mudar` troca na tela na hora, grava em
 * fila e volta ao que o servidor tem se a gravação falhar.
 */
export async function abrirListas(e, r, sinal) {
  const guardadas = Object.fromEntries(await Promise.all(LISTAS.map(async (lista) => (
    [lista, await pedir(rota`/api/estudos/${e}/rodadas/${r}/listas/${lista}`, { sinal })]))));
  const vistas = { ...guardadas };
  const filas = Object.fromEntries(LISTAS.map((l) => [l, Promise.resolve()]));
  const esperando = Object.fromEntries(LISTAS.map((l) => [l, 0]));
  const ouvintes = new Set();
  const avisar = (lista, origem) => { for (const ouvir of ouvintes) ouvir(lista, origem); };

  /** Troca os itens por `fazer(itens)`. A promessa falha com o erro do servidor. */
  function mudar(lista, fazer, origem) {
    const itens = fazer(vistas[lista].itens);
    vistas[lista] = { ...vistas[lista], itens, total: itens.length, pendentes: comparar(lista, guardadas[lista], itens) };
    esperando[lista] += 1;
    avisar(lista, origem);
    const gravacao = filas[lista].then(async () => {
      try {
        guardadas[lista] = await pedir(rota`/api/estudos/${e}/rodadas/${r}/listas/${lista}`, {
          metodo: "PUT", corpo: { itens: itens.map((i) => Object.fromEntries(CAMPOS[lista].map((c) => [c, i[c] ?? ""]))) },
        });
      } finally {
        esperando[lista] -= 1;
        if (!esperando[lista]) {
          vistas[lista] = guardadas[lista];
          avisar(lista, origem);
        }
      }
    });
    filas[lista] = gravacao.catch(() => {});
    return gravacao;
  }

  return {
    ver: (lista) => vistas[lista],
    mudar,
    incluir: (lista, itens, origem) => mudar(lista, (atuais) => [...atuais, ...itens], origem),
    retirar: (lista, item, origem) => mudar(lista, (atuais) => atuais.filter((i) => chaveDe(lista, i) !== chaveDe(lista, item)), origem),
    ouvir: (ouvir) => ouvintes.add(ouvir),
    /** Espera as gravações em curso. A preparação lê o disco, não a tela. */
    assentar: () => Promise.all(Object.values(filas)),
    /** As que o programa não conseguiu ler. Não estão vazias: não se sabe o que têm. */
    ilegiveis: () => LISTAS.filter((lista) => vistas[lista].ilegivel),
    /** Volta à lista que a última preparação usou. O servidor guarda o arquivo ruim. */
    async recuperar(lista) {
      guardadas[lista] = vistas[lista] = await pedir(rota`/api/estudos/${e}/rodadas/${r}/listas/${lista}/recuperar`, { metodo: "POST" });
      avisar(lista);
    },
    mostrarNoFinder: (lista) => pedir(rota`/api/estudos/${e}/rodadas/${r}/listas/${lista}/revelar`, { metodo: "POST" }),
    async reler() {
      await Promise.all(LISTAS.map(async (lista) => {
        guardadas[lista] = vistas[lista] = await pedir(rota`/api/estudos/${e}/rodadas/${r}/listas/${lista}`, { sinal });
        avisar(lista);
      }));
    },
  };
}

/** Compara com o que valeu na última preparação, como o servidor faz. */
function comparar(lista, guardada, itens) {
  if (!guardada.preparada) return { incluir: [], retirar: [] };
  const usados = [...guardada.itens.filter((i) => i.aplicada), ...guardada.pendentes.retirar];
  const antes = new Set(usados.map((i) => chaveDe(lista, i)));
  const depois = new Set(itens.map((i) => chaveDe(lista, i)));
  return {
    incluir: itens.filter((i) => !antes.has(chaveDe(lista, i))),
    retirar: usados.filter((i) => !depois.has(chaveDe(lista, i))),
  };
}
