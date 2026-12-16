// The link remains a native home link, including on touch screens.
(() => {
  for (const link of document.querySelectorAll('.bs-mark')) {
    const canvas = link.querySelector('canvas');
    if (!canvas) continue;
    const img = document.createElement('img');
    img.src = '/static/blackstar-mark.svg';
    img.alt = '';
    img.width = 46;
    img.height = 46;
    img.draggable = false;
    canvas.replaceWith(img);
  }
})();

// Optional per-column comparisons for small, plain numeric result tables.
(() => {
  const main = document.querySelector('main');
  if (!main || !window.MutationObserver) return;
  const tracked = new Map();
  function inspect(table) {
    tracked.get(table)?.remove();
    tracked.delete(table);
    table.querySelectorAll('td.bs-numeric').forEach(cell => {
      cell.classList.remove('bs-numeric');
      cell.style.removeProperty('--extent');
    });
    if (table.parentElement.closest("table") || table.rows.length < 3 || table.rows.length > 301 || table.closest('.deck')) return;
    const heads = Array.from(table.rows[0].cells);
    if (!heads.length || heads.length > 24) return;
    const rows = Array.from(table.rows).slice(1);
    const options = [];
    heads.forEach((head,index) => {
      const label = head.textContent.trim();
      if (head.tagName !== 'TH' || !label || label.length>42 || /\b(id|code|year|zip|rank|phone|date|postcode|identifier)\b/i.test(label)) return;
      const cells = rows.map(row => row.cells[index]);
      if (!cells.every(cell => cell && cell.tagName==='TD' && cell.colSpan===1 && cell.rowSpan===1 && !cell.childElementCount)) return;
      const strings = cells.map(cell => cell.textContent.trim());
      if (!strings.every(s => /^(?:0|[1-9]\d{0,11})(?:\.\d{1,8})?%?$/.test(s))) return;
      if (!strings.every(s => s.endsWith('%')===strings[0].endsWith('%'))) return;
      const values = strings.map(parseFloat);
      const max = Math.max(...values);
      if (max>Math.min(...values)) options.push({label,cells,values,max});
    });
    if (!options.length) return;
    const strip = document.createElement('div');
    strip.className = 'metric-tabs';
    strip.setAttribute('role','group');
    strip.setAttribute('aria-label','Compare values relative to the largest visible number in one column');
    for (const option of [null,...options]) {
      const button = document.createElement('button');
      button.type = 'button';
      button.textContent = option ? 'Bars · '+option.label : 'Table';
      button.setAttribute('aria-pressed',String(!option));
      button.addEventListener('click', () => {
        for (const tab of strip.children) tab.setAttribute('aria-pressed',String(tab===button));
        for (const item of options) item.cells.forEach((cell,i) => {
          cell.classList.toggle('bs-numeric',item===option);
          if (item===option) cell.style.setProperty('--extent',(item.values[i]/item.max*100)+'%');
          else cell.style.removeProperty('--extent');
        });
      });
      strip.append(button);
    }
    table.before(strip);
    tracked.set(table,strip);
  }
  main.querySelectorAll('table').forEach(inspect);
  const observer = new MutationObserver(records => {
    const changed = new Set();
    for (const record of records) {
      const table = record.target.closest?.('table');
      if (table) changed.add(table);
      for (const node of record.addedNodes) {
        if (node.matches?.('table')) changed.add(node);
        node.querySelectorAll?.('table').forEach(t => changed.add(t));
      }
    }
    for (const [table,strip] of tracked) {
      if (!main.contains(table)) { strip.remove(); tracked.delete(table); }
    }
    for (const table of changed) if (main.contains(table)) inspect(table);
  });
  observer.observe(main,{childList:true,subtree:true});
})();
