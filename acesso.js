/* Acesso aos paineis (Estoque/Terra Boa, Apucarana, Precos, Propostas).
   Tela de login que consulta a planilha "Senhas Paineis" (Google Sheets) atraves do
   Apps Script de login: o usuario e a senha sao conferidos NO SERVIDOR, na hora.
   Nao ha mais lista de senhas neste arquivo. Para cadastrar, trocar senha ou
   desligar alguem, basta editar a planilha (vale em ate 2 minutos).
   Obs.: protecao contra acesso pelo link; nao esconde o codigo-fonte da pagina. */
(function () {
  'use strict';
  var URL_LOGIN = 'https://script.google.com/macros/s/AKfycbzH6kGugpEP7pV00JUkHDYFrSog-hk53o1QPqr1XNEzOlKltJ_iIGolRwvBu50TsREzYA/exec';
  var CHAVE = 'gtf_acesso_v2', ULTIMO = 'gtf_acesso_ultimo_v2';
  var DIAS = 30;
  var caminho = (location.pathname || '').toLowerCase();
  var PAINEL = /tabela-precos/.test(caminho) ? 'precos'
             : /apucarana/.test(caminho) ? 'apucarana'
             : /propostas/.test(caminho) ? 'propostas'
             : 'estoque';

  var raiz = document.documentElement;
  var jaLogado = lerSessao();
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

  function lerSessao() {
    try {
      var s = JSON.parse(localStorage.getItem(CHAVE) || 'null');
      return (s && s.t && s.exp > Date.now()) ? s : null;
    } catch (e) { return null; }
  }
  function gravarSessao(s) { try { localStorage.setItem(CHAVE, JSON.stringify(s)); } catch (e) {} }
  function apagarSessao() { try { localStorage.removeItem(CHAVE); } catch (e) {} }

  function chamar(corpo) {
    corpo.painel = PAINEL;
    return fetch(URL_LOGIN + '?_fonte=1&t=' + Date.now(), {
      method: 'POST', body: JSON.stringify(corpo), cache: 'no-store'
    }).then(function (r) { return r.json(); });
  }

  function liberar(s) {
    raiz.classList.remove('gtf-trava');
    var t = document.getElementById('gtf-login'); if (t) t.remove();
    if (!document.getElementById('gtf-sair') && document.body) {
      var b = document.createElement('button');
      b.id = 'gtf-sair'; b.type = 'button';
      b.title = 'Sair (' + s.u + ')';
      b.textContent = '\uD83D\uDD12 Sair';
      b.onclick = function () { apagarSessao(); location.reload(); };
      document.body.appendChild(b);
    }
  }

  /* sessao ja existente: abre na hora e confirma com o servidor em segundo plano.
     Se a pessoa foi desligada, trocou de senha ou nao vale neste painel, volta ao login.
     Sem internet, mantem a sessao ate vencer. */
  function confirmarSessao(s) {
    chamar({ acao: 'verificar', token: s.t }).then(function (r) {
      if (r && r.erro === 'login') { apagarSessao(); location.reload(); }
    }).catch(function () {});
  }

  function montarLogin() {
    if (document.getElementById('gtf-login')) return;
    var d = document.createElement('div');
    d.id = 'gtf-login';
    d.innerHTML = '<div class="cx"><div class="topo"><b>Can\u00e7\u00e3o \u00b7 Comercial Varejo</b><span>Acesso restrito \u2013 entre com seu usu\u00e1rio</span></div>' +
      '<form autocomplete="on"><label for="gtf-u">Usu\u00e1rio (c\u00f3digo ou nome)</label>' +
      '<input id="gtf-u" name="username" autocomplete="username" autocapitalize="characters" required>' +
      '<label for="gtf-s">Senha</label><input id="gtf-s" name="password" type="password" inputmode="numeric" autocomplete="current-password" required>' +
      '<button type="submit">Entrar</button><div class="erro" id="gtf-e"></div></form></div>';
    document.body.appendChild(d);
    var ult = ''; try { ult = localStorage.getItem(ULTIMO) || ''; } catch (e) {}
    if (ult) d.querySelector('#gtf-u').value = ult;
    d.querySelector('form').addEventListener('submit', function (ev) {
      ev.preventDefault();
      var nome = d.querySelector('#gtf-u').value.trim(), senha = d.querySelector('#gtf-s').value.trim();
      var erro = d.querySelector('#gtf-e'), bt = d.querySelector('button');
      if (!nome) { erro.textContent = 'Informe seu usu\u00e1rio.'; return; }
      erro.textContent = ''; bt.disabled = true; bt.textContent = 'Entrando\u2026';
      chamar({ acao: 'login', usuario: nome, senha: senha }).then(function (r) {
        if (r && r.ok && r.token) {
          var s = { u: r.nome || nome, t: r.token, exp: Date.now() + DIAS * 864e5 };
          try { localStorage.setItem(ULTIMO, nome); } catch (e) {}
          gravarSessao(s); liberar(s);
        } else if (r && r.erro === 'bloqueado') {
          erro.textContent = 'Muitas tentativas erradas. Aguarde 15 minutos e tente de novo.';
        } else {
          erro.textContent = 'Usu\u00e1rio ou senha incorretos.';
          d.querySelector('#gtf-s').select();
        }
      }).catch(function () {
        erro.textContent = 'N\u00e3o consegui falar com o servidor. Verifique a internet e tente de novo.';
      }).then(function () { bt.disabled = false; bt.textContent = 'Entrar'; });
    });
    setTimeout(function () { var s = d.querySelector(ult ? '#gtf-s' : '#gtf-u'); if (s) s.focus(); }, 50);
  }

  function iniciar() {
    var s = jaLogado || lerSessao();
    if (s) { liberar(s); confirmarSessao(s); } else montarLogin();
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', iniciar); else iniciar();
})();
