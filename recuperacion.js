// Show recovery provenance without pretending heuristic names are verified.
(function () {
  'use strict';
  var script = document.currentScript;
  var root = new URL('.', script.src);
  document.addEventListener('DOMContentLoaded', function () {
    var note = document.createElement('p');
    note.style.cssText = 'padding:10px;background:#ffffd8;color:#111;font:14px Arial;text-align:center';
    var link = document.createElement('a');
    link.href = new URL('recuperadas/index.html', root).href;
    link.textContent = 'Ver todas las fotos recibidas y la revisión de imágenes faltantes';
    note.appendChild(link);
    note.appendChild(document.createTextNode(' · Asociaciones por heurística, no nombres originales comprobados.'));
    document.body.insertBefore(note, document.body.firstChild);
    fetch(new URL('recuperadas/manifest.json', root)).then(function (r) {
      if (!r.ok) throw new Error('Inventario no disponible');
      return r.json();
    }).then(function (manifest) {
      var records = {};
      manifest.historical_images.forEach(function (record) {
        records[new URL(record.path, root).href] = record;
      });
      var status = document.createElement('p');
      status.setAttribute('aria-live', 'polite');
      status.style.cssText = 'font:14px Arial;text-align:center;background:#ffffd8;padding:8px';
      var main = document.getElementById('imagen') || document.querySelector('img[name="myPicture"]');
      if (!main) return;
      main.parentNode.insertBefore(status, main.nextSibling);
      function update() {
        var record = records[main.src];
        if (!record || record.status !== 'restaurada') {
          status.textContent = 'Sin correspondencia segura entre las imágenes recibidas.';
          return;
        }
        status.textContent = 'Asociación heurística · confianza ' + record.confidence + ': ' + record.reason;
        main.title = status.textContent;
      }
      new MutationObserver(update).observe(main, {attributes:true, attributeFilter:['src']});
      update();
    }).catch(function () { /* The static recovery gallery remains accessible. */ });
  });
})();
