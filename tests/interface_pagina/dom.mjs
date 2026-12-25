/** Documento mínimo para testar os módulos da página no Node, sem navegador. */
class No extends EventTarget {
  constructor() { super(); this.filhos = []; this.pai = null; }
  get childNodes() { return this.filhos; }
  get children() { return this.filhos.filter((f) => f instanceof Elemento); }
  get childElementCount() { return this.children.length; }
  get firstElementChild() { return this.children[0] ?? null; }
  get isConnected() { let no = this; while (no.pai) no = no.pai; return no === globalThis.document.body; }
  get textContent() { return this.filhos.map((f) => f.textContent).join(""); }
  set textContent(texto) { this.replaceChildren(texto); }
  append(...novos) {
    for (const novo of novos) {
      const no = novo instanceof No ? novo : new Texto(novo);
      no.remove();
      no.pai = this;
      this.filhos.push(no);
    }
  }
  replaceChildren(...novos) {
    for (const filho of this.filhos) filho.pai = null;
    this.filhos = [];
    this.append(...novos);
  }
  remove() {
    if (!this.pai) return;
    this.pai.filhos = this.pai.filhos.filter((f) => f !== this);
    this.pai = null;
  }
  contains(outro) { for (let no = outro; no; no = no.pai) if (no === this) return true; return false; }
}
class Texto extends No {
  constructor(texto) { super(); this.texto = String(texto); }
  get textContent() { return this.texto; }
}
class Elemento extends No {
  constructor(tag) {
    super();
    this.localName = tag;
    this.atributos = new Map();
    this.className = "";
    this.dataset = {};
    this.variaveis = {};
    this.style = { setProperty: (nome, valor) => { this.variaveis[nome] = valor; }, removeProperty: (nome) => { delete this.variaveis[nome]; } };
    this.classList = {
      add: (c) => { if (!this.classList.contains(c)) this.className = `${this.className} ${c}`.trim(); },
      remove: (c) => { this.className = this.className.split(" ").filter((x) => x !== c).join(" "); },
      contains: (c) => this.className.split(" ").includes(c),
      toggle: (c, sim) => this.classList[sim ? "add" : "remove"](c),
    };
  }
  setAttribute(nome, valor) { this.atributos.set(nome, String(valor)); }
  getAttribute(nome) { return this.atributos.get(nome) ?? null; }
  removeAttribute(nome) { this.atributos.delete(nome); }
  focus() { globalThis.document.focado = this; }
  blur() { this.dispatchEvent(new Event("blur")); globalThis.document.focado = null; }
  get value() {
    if (this.valor !== undefined) return this.valor;
    const opcoes = this.localName === "select" ? this.querySelectorAll("option") : [];
    return (opcoes.find((o) => o.selected) ?? opcoes[0])?.value ?? "";
  }
  set value(valor) { this.valor = String(valor); }
  show() { this.open = true; }
  close() { this.open = false; this.dispatchEvent(new Event("close")); }
  click() { this.dispatchEvent(new Event("click")); }
  after(no) { const { pai } = this; no.remove(); no.pai = pai; pai.filhos.splice(pai.filhos.indexOf(this) + 1, 0, no); }
  get nextElementSibling() { const irmaos = this.pai?.children ?? []; return irmaos[irmaos.indexOf(this) + 1] ?? null; }
  closest(seletor) { for (let no = this; no; no = no.pai) if (no.combina?.(seletor)) return no; return null; }
  combina(seletor) {
    return seletor.split(",").map((s) => s.trim()).some((s) => (s.startsWith(".") ? this.classList.contains(s.slice(1)) : this.localName === s));
  }
  querySelectorAll(seletor) { return this.children.flatMap((f) => [...(f.combina(seletor) ? [f] : []), ...f.querySelectorAll(seletor)]); }
  querySelector(seletor) { return this.querySelectorAll(seletor)[0] ?? null; }
}

globalThis.Node = No;
globalThis.document = Object.assign(new EventTarget(), {
  createElement: (tag) => new Elemento(tag), focado: null, title: "", hidden: false,
});
document.body = new Elemento("body");
document.documentElement = new Elemento("html");
/** Tema do sistema na página de teste. Mude `matches` e dispare `change`. */
export const temaEscuro = Object.assign(new EventTarget(), { matches: false });
globalThis.matchMedia = () => temaEscuro;
Object.defineProperty(document, "activeElement", { get: () => (document.focado?.isConnected ? document.focado : document.body) });
const janela = new EventTarget();
globalThis.addEventListener = janela.addEventListener.bind(janela);
globalThis.dispatchEvent = janela.dispatchEvent.bind(janela);
globalThis.location = { hash: "#/e1/r01/analise/chd" };
const guardados = new Map();
Object.defineProperty(globalThis, "localStorage", { configurable: true, value: { getItem: (c) => guardados.get(c) ?? null, setItem: (c, v) => guardados.set(c, String(v)) } });
/** O que o botão "Copiar" pôs na área de transferência. */
export const copiado = [];
Object.defineProperty(globalThis, "navigator", { configurable: true, value: { clipboard: { writeText: async (texto) => { copiado.push(texto); } } } });

/** Pedidos feitos ao servidor, na ordem, e a função que responde a cada um. */
export const pedidos = [];
export function responderCom(responder) {
  pedidos.length = 0;
  globalThis.fetch = async (endereco, { method, body }) => {
    const pedido = { endereco, metodo: method, corpo: body ? JSON.parse(body) : undefined };
    pedidos.push(pedido);
    const { status = 200, dados } = responder(pedido);
    return { ok: status < 400, status, json: async () => dados };
  };
}
/** Põe um elemento no corpo da página de teste. */
export const naPagina = (...nos) => { document.body.replaceChildren(...nos.flat(Infinity).filter(Boolean)); return document.body; };
/** Botão ou link pelo texto. */
export const acharBotao = (no, texto) => no.querySelectorAll("button,a").find((b) => b.textContent === texto);
/** Espera as promessas em curso, e mais `ms` quando a página espera de propósito. */
export const esperar = (ms = 0) => new Promise((feito) => { setTimeout(feito, ms); });
/** Endereço de um módulo da página. */
export const modulo = (caminho) => new URL(`../../aqs_interface/estatico/js/${caminho}`, import.meta.url).href;
