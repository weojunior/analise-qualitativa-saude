const PROPRIEDADES = new Set(["value", "checked", "selected", "disabled", "indeterminate", "open"]);
let contador = 0;

/** Cria um elemento. Filho que não é nó entra como texto, nunca como HTML. */
export function h(tag, propriedades, ...filhos) {
  const elemento = document.createElement(tag);
  for (const [nome, valor] of Object.entries(propriedades ?? {})) {
    if (valor === null || valor === undefined || valor === false) continue;
    if (nome === "class") elemento.className = [valor].flat().filter(Boolean).join(" ");
    else if (nome === "variaveis") {
      for (const [chave, v] of Object.entries(valor)) elemento.style.setProperty(chave, v);
    } else if (nome === "dados") Object.assign(elemento.dataset, valor);
    else if (nome.startsWith("on")) elemento.addEventListener(nome.slice(2), valor);
    else if (PROPRIEDADES.has(nome)) elemento[nome] = valor;
    else elemento.setAttribute(nome, valor === true ? "" : String(valor));
  }
  elemento.append(...limparFilhos(filhos));
  return elemento;
}

/** Troca todo o conteúdo de um elemento. */
export function trocar(alvo, ...filhos) {
  alvo.replaceChildren(...limparFilhos(filhos));
  return alvo;
}

/** Muda o texto só quando ele é outro, para não repetir anúncio no leitor de tela. */
export function escrever(elemento, texto) {
  if (elemento.textContent !== texto) elemento.textContent = texto;
}

/** Gera um id único na página, para ligar rótulo e campo. */
export function novoId(prefixo = "id") {
  contador += 1;
  return `${prefixo}-${contador}`;
}

/** Espera sem chamar a função a cada evento seguido. */
export function adiar(funcao, ms) {
  let relogio = 0;
  const adiada = (...argumentos) => {
    clearTimeout(relogio);
    relogio = setTimeout(() => { relogio = 0; funcao(...argumentos); }, ms);
  };
  adiada.agora = (...argumentos) => {
    if (!relogio) return;
    clearTimeout(relogio);
    relogio = 0;
    funcao(...argumentos);
  };
  return adiada;
}

function limparFilhos(filhos) {
  return filhos.flat(Infinity)
    .filter((f) => f !== null && f !== undefined && f !== false && f !== true)
    .map((f) => (f instanceof Node ? f : String(f)));
}
