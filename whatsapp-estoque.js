/* Botão "Enviar no WhatsApp" - painéis de estoque Terra Boa (index.html) e Apucarana.
   Monta a mensagem padrão do grupo, copia para a área de transferência e abre o
   WhatsApp com ela pronta (a pessoa só escolhe o grupo e envia).

   De onde vem cada parte da mensagem:
   - Saudação (Bom dia / Boa tarde / Boa noite): horário em que o estoque MUDOU de
     verdade (ESTOQUE_MUDANCA.mudouEm). As rodadas de hora em hora sem mudança na
     planilha não contam.
   - Itens zerados: os que tinham saldo na mudança anterior e agora não têm
     (calculado pelo robô - ver registrar_mudanca_estoque no atualizar_estoque.py).
   - Carga a caminho: para cada zerado, as cargas da aba Programação de Cargas que já
     foram faturadas (com NF ou Kg FAT.) e carregadas até hoje. A previsão de descarga
     é a data de carregamento + 3 dias úteis (sábado e domingo não contam; feriado não
     é descontado). */
(function () {
  'use strict';

  var DIAS_UTEIS_DESCARGA = 3;
  var STATUS_IGNORADOS = /ENTREG|DESCARREG|RECEBID|CANCEL/;

  function pad(n) { return (n < 10 ? '0' : '') + n; }
  function ddmm(d) { return pad(d.getDate()) + '/' + pad(d.getMonth() + 1); }

  function lerData(txt) {
    var m = String(txt || '').match(/(\d{1,2})\/(\d{1,2})\/(\d{2,4})/);
    if (!m) return null;
    var ano = +m[3]; if (ano < 100) ano += 2000;
    return new Date(ano, +m[2] - 1, +m[1]);
  }

  function somarDiasUteis(data, n) {
    var d = new Date(data.getTime());
    while (n > 0) {
      d.setDate(d.getDate() + 1);
      var dow = d.getDay();
      if (dow !== 0 && dow !== 6) n--;
    }
    return d;
  }

  function fmtKg(v) {
    return Math.round(v).toLocaleString('pt-BR') + ' kg';
  }

  function saudacao() {
    var ts = (window.ESTOQUE_MUDANCA && ESTOQUE_MUDANCA.mudouEm) ||
             (typeof ULTIMA_ATUALIZACAO !== 'undefined' ? ULTIMA_ATUALIZACAO : '');
    var h = parseInt(String(ts).split('T')[1] || '', 10);
    if (isNaN(h)) h = new Date().getHours();
    if (h < 12) return 'Bom dia';
    if (h < 18) return 'Boa tarde';
    return 'Boa noite';
  }

  function cargasFaturadas(codigo) {
    var prog = (typeof PROGRAMACAO !== 'undefined' && PROGRAMACAO[codigo]) || [];
    var hoje = new Date(); hoje.setHours(23, 59, 59, 0);
    return prog.filter(function (e) {
      var faturada = (e.nf && String(e.nf).trim()) || (e.kgFat && e.kgFat > 0);
      var dt = lerData(e.data);
      var status = String(e.status || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toUpperCase();
      return faturada && dt && dt <= hoje && !STATUS_IGNORADOS.test(status);
    });
  }

  function linhaCarga(e) {
    var dt = lerData(e.data);
    var kg = e.kgFat && e.kgFat > 0 ? e.kgFat : e.kgProg;
    var prev = somarDiasUteis(dt, DIAS_UTEIS_DESCARGA);
    return '   🚚 Carregado em ' + ddmm(dt) +
      (kg ? ', ' + fmtKg(kg) + ' faturados' : '') +
      '. Descarga prevista até ' + ddmm(prev) +
      ' (até ' + DIAS_UTEIS_DESCARGA + ' dias úteis)';
  }

  function montarMensagem() {
    var link = location.origin + location.pathname;
    var linhas = [
      saudacao() + ' Pessoal,',
      '',
      link,
      '',
      'Estoque atualizado e pedidos em aberto'
    ];

    var zerados = (window.ESTOQUE_MUDANCA && ESTOQUE_MUDANCA.zerados) || [];
    if (zerados.length) {
      linhas.push('', '*Zeraram desde a última atualização:*');
      zerados.forEach(function (z) {
        linhas.push('• ' + z.n + (z.cc ? ' (Cód. Canção ' + z.cc + ')' : ''));
        cargasFaturadas(z.c).forEach(function (e) { linhas.push(linhaCarga(e)); });
      });
    }
    return linhas.join('\n');
  }

  function aviso(texto) {
    var t = document.getElementById('waToast');
    if (!t) {
      t = document.createElement('div');
      t.id = 'waToast';
      t.setAttribute('role', 'status');
      document.body.appendChild(t);
    }
    t.textContent = texto;
    t.classList.add('on');
    clearTimeout(t._timer);
    t._timer = setTimeout(function () { t.classList.remove('on'); }, 3200);
  }

  function copiar(texto) {
    if (navigator.clipboard && window.isSecureContext) {
      return navigator.clipboard.writeText(texto);
    }
    return new Promise(function (ok, falha) {
      var ta = document.createElement('textarea');
      ta.value = texto; ta.setAttribute('readonly', '');
      ta.style.position = 'fixed'; ta.style.opacity = '0';
      document.body.appendChild(ta); ta.select();
      try { document.execCommand('copy') ? ok() : falha(); } catch (e) { falha(e); }
      document.body.removeChild(ta);
    });
  }

  function enviar() {
    var msg = montarMensagem();
    // Abre o WhatsApp primeiro, ainda dentro do clique (senão o navegador bloqueia a janela).
    window.open('https://api.whatsapp.com/send?text=' + encodeURIComponent(msg), '_blank', 'noopener');
    copiar(msg).then(
      function () { aviso('Mensagem copiada e WhatsApp aberto'); },
      function () { aviso('WhatsApp aberto com a mensagem'); }
    );
  }

  var css =
    '.wa-btn{flex:0 0 auto;width:auto!important;display:inline-flex;align-items:center;justify-content:center;gap:8px;' +
    'padding:11px 18px!important;color:#128C4A!important;font-weight:700;white-space:nowrap}' +
    '.wa-btn:hover{border-color:#25D366!important;color:#0e6e3a!important}' +
    'html[data-theme="dark"] .wa-btn{color:#4ade80!important}' +
    'html[data-theme="dark"] .wa-btn:hover{color:#86efac!important}' +
    '.wa-btn svg{width:18px;height:18px;flex:0 0 auto}' +
    '.wa-btn:focus-visible{outline:2px solid #25D366;outline-offset:2px}' +
    '@media(max-width:560px){.wa-btn .wa-txt-longo{display:none}}' +
    '@media(min-width:561px){.wa-btn .wa-txt-curto{display:none}}' +
    '#waToast{position:fixed;left:50%;bottom:24px;transform:translate(-50%,16px);opacity:0;pointer-events:none;' +
    'background:#1f2a24;color:#fff;padding:10px 16px;border-radius:10px;font:600 14px system-ui,sans-serif;' +
    'box-shadow:0 10px 30px rgba(0,0,0,.3);transition:opacity .2s,transform .2s;z-index:99999}' +
    '#waToast.on{opacity:1;transform:translate(-50%,0)}' +
    '@media(prefers-reduced-motion:reduce){#waToast{transition:none}}' +
    '@media print{.wa-btn,#waToast{display:none!important}}';

  var ICONE = '<svg viewBox="0 0 24 24" aria-hidden="true" fill="currentColor"><path d="M12 2a10 10 0 0 0-8.6 15.1L2 22l5-1.3A10 10 0 1 0 12 2zm0 18.2a8.2 8.2 0 0 1-4.2-1.2l-.3-.2-3 .8.8-2.9-.2-.3A8.2 8.2 0 1 1 12 20.2zm4.5-6.1c-.2-.1-1.5-.7-1.7-.8-.2-.1-.4-.1-.6.1l-.8 1c-.1.2-.3.2-.5.1a6.7 6.7 0 0 1-3.3-2.9c-.3-.4.2-.4.7-1.4.1-.2 0-.3 0-.4l-.8-1.8c-.2-.5-.4-.4-.6-.4h-.5a1 1 0 0 0-.7.3 3 3 0 0 0-.9 2.2 5.2 5.2 0 0 0 1.1 2.7 11.8 11.8 0 0 0 4.5 4c1.7.7 2.3.8 3.2.6.5-.1 1.5-.6 1.7-1.2.2-.6.2-1.1.2-1.2-.1-.1-.2-.2-.5-.3z"/></svg>';

  function iniciar() {
    if (document.getElementById('waBtn')) return;
    var wrap = document.querySelector('.report-btn-wrap');
    if (!wrap) return;

    var st = document.createElement('style');
    st.id = 'wa-estoque-css';
    st.textContent = css;
    document.head.appendChild(st);

    var btn = document.createElement('button');
    btn.type = 'button';
    btn.id = 'waBtn';
    btn.className = 'report-btn wa-btn';
    btn.title = 'Copiar a mensagem padrão e abrir o WhatsApp';
    btn.innerHTML = ICONE + '<span class="wa-txt-longo">Enviar no WhatsApp</span><span class="wa-txt-curto">WhatsApp</span>';
    btn.addEventListener('click', enviar);

    var print = document.getElementById('printReportBtn');
    wrap.insertBefore(btn, print || null);
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', iniciar);
  } else {
    iniciar();
  }
})();
