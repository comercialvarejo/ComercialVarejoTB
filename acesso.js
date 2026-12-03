/* Acesso aos painéis (Terra Boa, Apucarana, Preços, Propostas).
   Tela de login com as mesmas senhas do Painel de Vendedores.
   As senhas NÃO ficam aqui: só um "resumo" (SHA-256) de nome + senha.
   Para trocar/incluir senha, gere este arquivo de novo (peça ao Claude).
   Obs.: proteção contra acesso pelo link; não esconde o código-fonte. */
(function () {
  'use strict';
  var SAL = 'gtf-acesso-v1', CHAVE = 'gtf_acesso_v1', DIAS = 30;
  var USUARIOS = [["Vendedores","ALEXANDRE CONSTANTIN FLORENCIO","6a6114f03050baf0729bb0700beb2704c0e33f87aaef04d745e4a1f202bdacdc"],["Vendedores","ALEXANDRE OSVALDO TICIANEL MAZZER","39f1945b70cc2f8ffe08ace1d627520afa09ebdf50bd5a862af83029ae030f0d"],["Vendedores","BOIADEIRO REPRESENTACOES COMERCIAIS LTDA","289281056ed6c41faf74861e938d920a6dd1769f763477c3e29f7d8667bea51e"],["Vendedores","EBER BORGES","1aefc3a599b440e3d6b18acfb9f1183280ab2d0080462ef089642174780a220f"],["Vendedores","FERNANDO HENRIQUE DE FARIAS DOS SANTOS","d131d0b99bd7ad3effd54d6f492fb114e2cc67264b71174fa50c7311db3c6c70"],["Vendedores","JAIME ROBERTO PITTA","bb83a800f7513968ef27ef9e98807d72930b9b455e5fd5afc1e76e73e135b5f1"],["Vendedores","JONATAS WESLEY RODRIGUES DOS SANTOS","dd39715c88e8246075167740490a94ea74e3dd8432d422194deb104664872350"],["Vendedores","LUIZ HENRIQUE DOS SANTOS SALMASO","cf8faf4f6365efbac32a336105182c3afabb73b3355fbbe47ee53c56532e41c5"],["Vendedores","MAICON DOUGLAS KARPOVICZ","a7cee85738b7c81dc9d418e5829387da9d41be42552ace08e049170bdb57712f"],["Vendedores","MATHEUS AUGUSTO LINJARDI PEREIRA","16e86ea6f8765ede66892a833db4925d348728c58a4a1bb2b95a41c7d21f14cc"],["Vendedores","MAYCON RODRIGO PUPULIN","27e193bfdac719960680d5a87c0b97fed7ace19b963bbbe540dcc24f661f1cd1"],["Vendedores","PEDRO HENRIQUE DA COSTA LEONEL","82cdb379bddfc6c9c579f7c7d656c99a0040967f5b07c80abf192abd094ce358"],["Vendedores","RAFAEL DE OLIVEIRA GOMES","8e08e8a5907ef246e39e529c7830774fe7fa04f32ecde8c7a27c5a2b3bc2257a"],["Vendedores","SERGIO FABIANO NEIVERTH","acc1a933dcf5d600ec5305a112a1c537e3bbb6bf0cc7d619c2e0555ad8d557a4"],["Vendedores","TIAGO FERNANDO RADIN","c88a16c518eeb7acdcdab8c7ef329a911958e8652db339300a695438d740e23a"],["Vendedores","WELKER FALEIROS MENDES","d1e6419b3db548f6084e7817c9ad959b53f5417c9b15281ce8e7485f0055ae7c"],["Vendedores","WILLIAN TESTA","05912db88b6b5f4c704bd7e84dd41d026e361482c09405e58d235dc6cc9723b4"],["Supervisores","LEONARDO MERELLES GONSALVES (Supervisor)","c8e2319a5c2b75f0fbbd4ccd032789385770b9509bf6081960d04d362286103d"],["Supervisores","RAFAEL DE OLIVEIRA GOMES (Supervisor)","7ebd4d0b0a9ef9b17d81b2bc13120502770651891b555af5b2f0abc6b52d7d03"],["Coordenação e equipe","MIGUEL AUGUSTO TRINDADE (Coordenador)","f70f18be640962904a17cdd26013dd49b844fa31910085fd580cc0f820f047dc"],["Coordenação e equipe","Administrador","6661224f77fb1b2b6e6968e734e9c5c4ac5c1c128edef985d54180a13d50b8d3"],["Coordenação e equipe","PAULO NETO (Analista)","e44ef5fd74f9faf85613118d0effdf2015a8d7db6eb9040775ac19c7f9403d77"],["Coordenação e equipe","KENZO (Assistente)","173093c904e02342b27f13c3ef270fb41fc928776b5dd16fa4a289344fdf9b68"],["Coordenação e equipe","GEOVANA NADAL (Assistente)","87b65c46eb420357c4b307281b89627392d1e5b232bc3e4e569bd6d70c86b8dc"]];

  var raiz = document.documentElement;
  var jaLogado = null;
  try { jaLogado = sessaoValida(); } catch (e) {}
  if (!jaLogado) raiz.classList.add('gtf-trava');
  var css = document.createElement('style');
  css.id = 'gtf-acesso-css';
  css.textContent =
    'html.gtf-trava body>*:not(#gtf-login){display:none!important}' +
    'html.gtf-trava body{overflow:hidden!important}' +
    '#gtf-login{position:fixed;inset:0;z-index:2147483000;display:flex;align-items:center;justify-content:center;padding:20px;' +
    'background:linear-gradient(135deg,#f0471c,#b51a11);font-family:"Segoe UI",system-ui,-apple-system,Roboto,Arial,sans-serif}' +
    '#gtf-login .cx{width:100%;max-width:380px;background:#fff;border-radius:18px;box-shadow:0 20px 60px rgba(60,8,4,.35);overflow:hidden}' +
    '#gtf-login .topo{background:#d11f12;color:#fff;padding:20px 22px}' +
    '#gtf-login .topo b{display:block;font-size:19px}#gtf-login .topo span{font-size:12.5px;opacity:.9}' +
    '#gtf-login form{padding:20px 22px 22px}' +
    '#gtf-login label{display:block;font-size:12.5px;font-weight:700;color:#4a3f38;margin:0 0 6px}' +
    '#gtf-login select,#gtf-login input{width:100%;box-sizing:border-box;padding:11px 12px;border:1.5px solid #e3d7cc;border-radius:10px;font-size:16px;margin-bottom:14px;background:#fff;color:#241b15}' +
    '#gtf-login select:focus,#gtf-login input:focus{outline:none;border-color:#d11f12}' +
    '#gtf-login button{width:100%;padding:12px;border:0;border-radius:10px;background:#d11f12;color:#fff;font-size:15px;font-weight:700;cursor:pointer}' +
    '#gtf-login button:disabled{opacity:.6}' +
    '#gtf-login .erro{color:#c0261a;font-size:13px;min-height:18px;margin-top:10px;text-align:center}' +
    '#gtf-sair{position:fixed;right:12px;bottom:12px;z-index:2147482000;border:0;border-radius:20px;padding:7px 12px;font-size:12px;font-weight:600;' +
    'background:rgba(36,27,21,.82);color:#fff;cursor:pointer;font-family:"Segoe UI",system-ui,sans-serif;box-shadow:0 4px 14px rgba(0,0,0,.25)}' +
    '@media print{#gtf-sair,#gtf-login{display:none!important}}';
  (document.head || raiz).appendChild(css);

  function hex(buf) {
    return Array.prototype.map.call(new Uint8Array(buf), function (b) { return ('0' + b.toString(16)).slice(-2); }).join('');
  }
  function resumo(nome, senha) {
    var dados = new TextEncoder().encode(SAL + '|' + nome + '|' + senha);
    return crypto.subtle.digest('SHA-256', dados).then(hex);
  }
  function lerSessao() {
    try { return JSON.parse(localStorage.getItem(CHAVE) || 'null'); } catch (e) { return null; }
  }
  function gravarSessao(s) { try { localStorage.setItem(CHAVE, JSON.stringify(s)); } catch (e) {} }
  function apagarSessao() { try { localStorage.removeItem(CHAVE); } catch (e) {} }
  function usuario(nome) {
    for (var i = 0; i < USUARIOS.length; i++) if (USUARIOS[i][1] === nome) return USUARIOS[i];
    return null;
  }
  /* sessão vale 30 dias e cai sozinha se a senha daquela pessoa mudar */
  function sessaoValida() {
    var s = lerSessao();
    if (!s || !s.u || !s.h || !(s.exp > Date.now())) return null;
    var u = usuario(s.u);
    return (u && u[2] === s.h) ? s : null;
  }
  function liberar(s) {
    raiz.classList.remove('gtf-trava');
    var t = document.getElementById('gtf-login'); if (t) t.remove();
    if (!document.getElementById('gtf-sair') && document.body) {
      var b = document.createElement('button');
      b.id = 'gtf-sair'; b.type = 'button';
      b.title = 'Sair (' + s.u + ')';
      b.textContent = '🔒 Sair';
      b.onclick = function () { apagarSessao(); location.reload(); };
      document.body.appendChild(b);
    }
  }
  function montarLogin() {
    if (document.getElementById('gtf-login')) return;
    var grupos = {}, ordem = [];
    USUARIOS.forEach(function (u) { if (!grupos[u[0]]) { grupos[u[0]] = []; ordem.push(u[0]); } grupos[u[0]].push(u[1]); });
    var opts = '<option value="">Selecione seu nome</option>';
    ordem.forEach(function (g) {
      opts += '<optgroup label="' + g + '">' + grupos[g].map(function (n) {
        return '<option>' + n.replace(/&/g, '&amp;').replace(/</g, '&lt;') + '</option>';
      }).join('') + '</optgroup>';
    });
    var d = document.createElement('div');
    d.id = 'gtf-login';
    d.innerHTML = '<div class="cx"><div class="topo"><b>Canção · Comercial Varejo</b><span>Acesso restrito – entre com seu usuário</span></div>' +
      '<form autocomplete="on"><label for="gtf-u">Usuário</label><select id="gtf-u" required>' + opts + '</select>' +
      '<label for="gtf-s">Senha</label><input id="gtf-s" type="password" inputmode="numeric" autocomplete="current-password" required>' +
      '<button type="submit">Entrar</button><div class="erro" id="gtf-e"></div></form></div>';
    document.body.appendChild(d);
    var ult = (lerSessao() || {}).u; if (ult && usuario(ult)) d.querySelector('#gtf-u').value = ult;
    d.querySelector('form').addEventListener('submit', function (ev) {
      ev.preventDefault();
      var nome = d.querySelector('#gtf-u').value, senha = d.querySelector('#gtf-s').value.trim();
      var erro = d.querySelector('#gtf-e'), bt = d.querySelector('button');
      if (!nome) { erro.textContent = 'Selecione seu nome.'; return; }
      var u = usuario(nome);
      bt.disabled = true;
      resumo(nome, senha).then(function (h) {
        bt.disabled = false;
        if (!u || h !== u[2]) { erro.textContent = 'Senha incorreta.'; d.querySelector('#gtf-s').select(); return; }
        var s = { u: nome, h: h, exp: Date.now() + DIAS * 864e5 };
        gravarSessao(s); liberar(s);
      }).catch(function () { bt.disabled = false; erro.textContent = 'Não foi possível verificar a senha neste navegador.'; });
    });
    setTimeout(function () { var s = d.querySelector(ult ? '#gtf-s' : '#gtf-u'); if (s) s.focus(); }, 50);
  }
  function iniciar() {
    var s = jaLogado || sessaoValida();
    if (s) liberar(s); else montarLogin();
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', iniciar); else iniciar();
})();
