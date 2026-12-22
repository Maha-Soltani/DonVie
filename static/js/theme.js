// Thème clair / nuit : suit le réglage du système tant que le visiteur n'a pas choisi,
// puis mémorise son choix. Synchronise aussi Bootstrap (data-bs-theme) et la barre du navigateur.
(function () {
  var cle = 'donvie-theme';
  var racine = document.documentElement;
  var bouton = document.querySelector('[data-theme-toggle]');
  var systeme = window.matchMedia ? window.matchMedia('(prefers-color-scheme: dark)') : null;
  var COULEURS_BARRE = { dark: '#0f1218', light: '#ffffff' };
  var minuteurFondu = null;

  function choixSauvegarde() {
    try {
      var c = localStorage.getItem(cle);
      return (c === 'dark' || c === 'light') ? c : null;
    } catch (e) {
      return null;
    }
  }

  function themeActuel() {
    return choixSauvegarde() || (systeme && systeme.matches ? 'dark' : 'light');
  }

  function couleurBarre(theme) {
    var meta = document.querySelector('meta[name="theme-color"]');
    if (!meta) {
      meta = document.createElement('meta');
      meta.name = 'theme-color';
      document.head.appendChild(meta);
    }
    meta.content = COULEURS_BARRE[theme];
  }

  function appliquer(theme, animer) {
    if (animer) {
      // Fondu doux des couleurs pendant le changement de thème (pas au chargement)
      racine.classList.add('theme-fade');
      clearTimeout(minuteurFondu);
      minuteurFondu = setTimeout(function () { racine.classList.remove('theme-fade'); }, 500);
    }

    var nuit = theme === 'dark';
    racine.dataset.theme = nuit ? 'dark' : 'light';
    racine.setAttribute('data-bs-theme', nuit ? 'dark' : 'light');
    couleurBarre(nuit ? 'dark' : 'light');

    if (!bouton) return;
    bouton.setAttribute('aria-pressed', nuit ? 'true' : 'false');
    bouton.setAttribute('aria-label', nuit ? 'Activer le mode jour' : 'Activer le mode nuit');
    var icone = bouton.querySelector('i');
    var libelle = bouton.querySelector('span');
    if (icone) {
      icone.className = nuit ? 'fas fa-sun' : 'fas fa-moon';
      if (animer) {
        icone.classList.add('theme-icone-anim');
        setTimeout(function () { icone.classList.remove('theme-icone-anim'); }, 600);
      }
    }
    if (libelle) libelle.textContent = nuit ? 'Mode jour' : 'Mode nuit';
  }

  appliquer(themeActuel(), false);

  if (bouton) {
    bouton.addEventListener('click', function () {
      var theme = racine.dataset.theme === 'dark' ? 'light' : 'dark';
      try { localStorage.setItem(cle, theme); } catch (e) {}
      appliquer(theme, true);
    });
  }

  // Le système passe en mode nuit / jour : on suit, sauf si le visiteur a fait un choix
  if (systeme) {
    var surChangementSysteme = function () {
      if (!choixSauvegarde()) appliquer(themeActuel(), true);
    };
    if (systeme.addEventListener) systeme.addEventListener('change', surChangementSysteme);
    else if (systeme.addListener) systeme.addListener(surChangementSysteme);
  }

  // Un autre onglet change le thème : on le suit
  window.addEventListener('storage', function (e) {
    if (e.key === cle) appliquer(themeActuel(), true);
  });
})();