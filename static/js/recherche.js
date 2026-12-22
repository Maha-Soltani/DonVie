// Recherche dans la page d'accueil : questions de la FAQ, centres et légendes de la galerie.
// Le formulaire du menu envoie « ?q=... » vers l'accueil ; ce script lit ce paramètre.
// Seuls les MOTS ENTIERS correspondants sont surlignés (« don » ne trouve pas « donneur »).
(function () {
  var params = new URLSearchParams(window.location.search);
  var q = (params.get('q') || '').trim();

  var champ = document.querySelector('.navbar-search input[name="q"]');
  if (champ && q) champ.value = q;
  if (!q) return;

  var MOT = /[\p{L}\p{M}\p{N}]+/gu;

  // Sans accents ni majuscules, pour que « gabes » trouve « Gabès »
  function normaliser(texte) {
    return texte.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
  }

  // Pluriel simple : « plaquettes » et « plaquette » sont le même mot
  function racine(mot) {
    return mot.length > 3 ? mot.replace(/[sx]$/, '') : mot;
  }

  var termes = (normaliser(q).match(MOT) || [])
    .filter(function (mot) { return mot.length >= 2; })
    .map(racine);
  if (!termes.length) return;

  function motTrouve(mot) {
    return termes.indexOf(racine(normaliser(mot))) !== -1;
  }

  // Vrai si chaque mot cherché apparaît comme mot entier dans le texte
  function correspond(texte) {
    var presents = {};
    (texte.match(MOT) || []).forEach(function (mot) {
      presents[racine(normaliser(mot))] = true;
    });
    return termes.every(function (t) { return presents[t]; });
  }

  // Entoure de <mark> (rouge clair) uniquement les mots trouvés
  function surligner(element) {
    var marcheur = document.createTreeWalker(element, NodeFilter.SHOW_TEXT, null);
    var noeuds = [];
    while (marcheur.nextNode()) noeuds.push(marcheur.currentNode);

    noeuds.forEach(function (noeud) {
      var texte = noeud.nodeValue;
      var re = new RegExp(MOT.source, 'gu');
      var plages = [];
      var m;
      while ((m = re.exec(texte)) !== null) {
        if (motTrouve(m[0])) plages.push([m.index, m.index + m[0].length]);
      }
      if (!plages.length) return;

      var morceau = document.createDocumentFragment();
      var curseur = 0;
      plages.forEach(function (pl) {
        if (pl[0] > curseur) morceau.appendChild(document.createTextNode(texte.slice(curseur, pl[0])));
        var mark = document.createElement('mark');
        mark.className = 'recherche-mot';
        mark.textContent = texte.slice(pl[0], pl[1]);
        morceau.appendChild(mark);
        curseur = pl[1];
      });
      if (curseur < texte.length) morceau.appendChild(document.createTextNode(texte.slice(curseur)));
      noeud.parentNode.replaceChild(morceau, noeud);
    });
  }

  function liste(selecteur) {
    return Array.prototype.slice.call(document.querySelectorAll(selecteur));
  }

  // --- 1. Questions de la FAQ (titre + réponse) : celles dont le titre correspond passent en premier
  var questions = liste('#questions .accordion-item').filter(function (el) {
    return correspond(el.textContent);
  });
  questions.sort(function (a, b) {
    var ta = correspond(a.querySelector('.accordion-button').textContent) ? 1 : 0;
    var tb = correspond(b.querySelector('.accordion-button').textContent) ? 1 : 0;
    return tb - ta;
  });

  // --- 2. Centres : nom, adresse et type
  var centres = liste('#centres .centre-card').filter(function (carte) {
    var texte = '';
    carte.querySelectorAll('h3, p, .badge').forEach(function (n) { texte += ' ' + n.textContent; });
    return correspond(texte);
  });

  // --- 3. Photos : légende
  var photos = [];
  liste('#galerieCarousel .carousel-item').forEach(function (item, i) {
    var legende = item.querySelector('figcaption');
    if (legende && correspond(legende.textContent)) photos.push({ index: i, legende: legende });
  });

  // --- Surlignage des mots trouvés, et ouverture des questions concernées
  questions.forEach(function (el) {
    surligner(el);
    // Toutes les questions trouvées s'ouvrent, pour que les mots surlignés soient visibles
    var contenu = el.querySelector('.accordion-collapse');
    bootstrap.Collapse.getOrCreateInstance(contenu, { toggle: false, parent: null }).show();
  });
  centres.forEach(function (carte) {
    carte.querySelectorAll('h3, p').forEach(surligner);
  });
  photos.forEach(function (p) { surligner(p.legende); });

  if (photos.length) {
    var carrousel = document.getElementById('galerieCarousel');
    bootstrap.Carousel.getOrCreateInstance(carrousel).to(photos[0].index);
  }

  // --- Défilement jusqu'au premier mot trouvé
  var cible = null;
  if (questions.length) cible = questions[0].querySelector('mark.recherche-mot') || questions[0];
  else if (centres.length) cible = centres[0].querySelector('mark.recherche-mot') || centres[0];
  else if (photos.length) cible = document.getElementById('galerieCarousel');

  if (cible) {
    setTimeout(function () {
      cible.scrollIntoView({ behavior: 'smooth', block: 'center' });
    }, 450);
  }

  // --- Message flottant récapitulatif
  function pluriel(n, mot) { return n + ' ' + mot + (n > 1 ? 's' : ''); }

  var parties = [];
  if (questions.length) parties.push(pluriel(questions.length, 'question'));
  if (centres.length) parties.push(pluriel(centres.length, 'centre'));
  if (photos.length) parties.push(pluriel(photos.length, 'photo'));

  var texteMessage = parties.length
    ? 'Résultats pour « ' + q + ' » : ' + parties.join(', ') + '.'
    : 'Aucun résultat pour « ' + q + ' ».';

  var conteneur = document.createElement('div');
  conteneur.className = 'toast-container position-fixed bottom-0 start-50 translate-middle-x p-3';
  var toast = document.createElement('div');
  toast.className = 'toast align-items-center border-0 ' + (parties.length ? 'text-bg-success' : 'text-bg-danger');
  toast.setAttribute('role', 'status');
  toast.setAttribute('data-bs-delay', parties.length ? '7000' : '10000');
  var interieur = document.createElement('div');
  interieur.className = 'd-flex';
  var corps = document.createElement('div');
  corps.className = 'toast-body';
  corps.textContent = (parties.length ? '🔎 ' : '⚠️ ') + texteMessage;   // textContent : jamais de HTML injecté
  var fermer = document.createElement('button');
  fermer.type = 'button';
  fermer.className = 'btn-close btn-close-white me-2 m-auto';
  fermer.setAttribute('data-bs-dismiss', 'toast');
  fermer.setAttribute('aria-label', 'Fermer');
  interieur.appendChild(corps);
  interieur.appendChild(fermer);
  toast.appendChild(interieur);
  conteneur.appendChild(toast);
  document.body.appendChild(conteneur);
  bootstrap.Toast.getOrCreateInstance(toast).show();
})();