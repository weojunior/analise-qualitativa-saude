import { enderecoDoArquivo, pedir, rota } from "../api.js";
import { h } from "../dom.js";
import { estado } from "../estado.js";
import { botao } from "./acao.js";
import { leituraDaFigura } from "./interpretacao.js";

/** Mostra no Finder um arquivo da rodada aberta, ou a pasta de saída sem `arquivo`. */
export function mostrarNoFinder(arquivo) {
  return pedir(rota`/api/estudos/${estado.estudo.id}/rodadas/${estado.rodada.id}/revelar`, { corpo: arquivo ? { arquivo } : {} });
}

/**
 * Figura do pipeline, na folha branca. Clique amplia. `ficha` é o item de
 * `figuras` da rota de resultados, e `versao` (a data da análise) evita a
 * figura antiga guardada no navegador. Embaixo vai a leitura desta rodada ou, sem
 * ela, a frase fixa do catálogo. Com `medidas`, o lugar da figura fica guardado
 * antes de ela carregar, e a página não pula.
 */
export function figura(ficha, { alt = ficha.titulo, largura, versao } = {}) {
  const src = enderecoDoArquivo(estado.estudo.id, estado.rodada.id, ficha.arquivo, { versao });
  const m = ficha.medidas;
  return h("figure", { class: ["figura", m && "medida"], variaveis: m && { "--razao": String(m.largura / m.altura), "--largura": `${m.largura}px` } },
    imagemQueAmplia(ficha, src, { alt, largura }),
    h("figcaption", null, leituraDaFigura(ficha) || ficha.descricao || ficha.titulo));
}

/** A imagem dentro do botão que a abre em tamanho grande. `ficha.arquivo` falta na figura que não é da pasta de saída. */
export function imagemQueAmplia(ficha, src, { alt = ficha.titulo, largura } = {}) {
  return h("button", { type: "button", class: "ampliar", "aria-label": `Ampliar a figura: ${ficha.titulo}`, onclick: () => ampliar(ficha, src, alt) },
    h("img", { src, alt, width: largura, loading: "lazy", decoding: "async" }));
}

function ampliar(ficha, src, alt) {
  const dialogo = h("dialog", { class: "folha", "aria-label": ficha.titulo });
  const fechar = () => dialogo.close();
  dialogo.append(
    h("header", null, h("h2", null, ficha.titulo), h("div", { class: "acoes" },
      navigator.clipboard?.write && botao("Copiar imagem", { emCurso: "Copiando", aoClicar: () => copiarImagem(src) }),
      ficha.arquivo && botao("Mostrar no Finder", { aoClicar: () => mostrarNoFinder(ficha.arquivo) }),
      botao("Fechar", { aoClicar: fechar }))),
    h("img", { src, alt }));
  dialogo.addEventListener("close", () => dialogo.remove());
  dialogo.addEventListener("click", (evento) => { if (evento.target === dialogo) fechar(); });
  document.body.append(dialogo);
  dialogo.showModal();
}

async function copiarImagem(src) {
  // o Safari exige a promessa dentro do ClipboardItem, no mesmo clique
  const imagem = fetch(src).then((resposta) => resposta.blob());
  await navigator.clipboard.write([new ClipboardItem({ "image/png": imagem })]);
}
