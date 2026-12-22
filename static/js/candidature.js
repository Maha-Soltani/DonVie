// Formulaire « Candidater » : validation dans le navigateur, message sur la santé
// et confirmation avec récapitulatif avant l'envoi.
// La vraie validation reste faite côté serveur (Django).
(function () {
  var form = document.getElementById('form');
  var err = document.getElementById('err');
  if (!form) return;

  function v(id) {
    return document.getElementById(id).value.trim();
  }

  function stop(e, message) {
    e.preventDefault();
    err.textContent = message;
  }

  // --- Fenêtres flottantes (si elles sont absentes de la page, le formulaire
  //     fonctionne quand même, simplement sans ces messages)
  var elSante = document.getElementById('modalSante');
  var elConfirmation = document.getElementById('modalConfirmation');
  var modalSante = (elSante && window.bootstrap) ? new bootstrap.Modal(elSante) : null;
  var modalConfirmation = (elConfirmation && window.bootstrap) ? new bootstrap.Modal(elConfirmation) : null;

  // --- Message flottant quand on coche la déclaration de santé
  var sante = document.getElementById('sante');
  var decocher = document.getElementById('sante-decocher');
  if (sante && modalSante) {
    sante.addEventListener('change', function () {
      if (sante.checked) modalSante.show();
    });
  }
  if (sante && decocher) {
    decocher.addEventListener('click', function () { sante.checked = false; });
  }

  // --- Confirmation avec récapitulatif
  var recap = document.getElementById('recap');

  function dateFr(iso) {
    var p = iso.split('-');
    return p.length === 3 ? p[2] + '/' + p[1] + '/' + p[0] : iso;
  }

  function texteChoisi(id) {
    var select = document.getElementById(id);
    return select.options[select.selectedIndex].text;
  }

  function nomFichier(id) {
    var f = document.getElementById(id).files[0];
    return f ? f.name : '—';
  }

  function remplirRecap() {
    var lignes = [
      ['Nom', v('nom')],
      ['Prénom', v('prenom')],
      ['Date de naissance', dateFr(v('naiss'))],
      ['Sexe', texteChoisi('sexe')],
      ['N° de CIN', v('cin')],
      ['Téléphone', v('tel')],
      ['Email', v('mail')],
      ['Ville', v('ville')],
      ['Groupe sanguin', texteChoisi('gs')],
      ['Poids', v('poids') + ' kg'],
      ['Carte CIN – recto', nomFichier('cin_recto')],
      ['Carte CIN – verso', nomFichier('cin_verso')],
      ['Déclaration de santé', (sante && sante.checked) ? 'Cochée' : 'Non cochée']
    ];
    recap.textContent = '';
    lignes.forEach(function (ligne) {
      var dt = document.createElement('dt');
      dt.className = 'col-sm-5';
      dt.textContent = ligne[0];
      var dd = document.createElement('dd');
      dd.className = 'col-sm-7';
      dd.textContent = ligne[1];       // textContent : jamais de HTML injecté
      recap.appendChild(dt);
      recap.appendChild(dd);
    });
  }

  form.addEventListener('submit', function (e) {
    err.textContent = '';
    var req = ['nom', 'prenom', 'naiss', 'sexe', 'cin', 'tel', 'mail', 'ville', 'poids'];

    for (var i = 0; i < req.length; i++) {
      if (!v(req[i])) {
        return stop(e, 'Veuillez remplir tous les champs obligatoires.');
      }
    }

    // Carte CIN : recto et verso obligatoires (JPG ou PNG, 5 Mo maximum)
    var fichiers = ['cin_recto', 'cin_verso'];
    for (var j = 0; j < fichiers.length; j++) {
      var f = document.getElementById(fichiers[j]).files[0];
      if (!f) {
        return stop(e, 'Veuillez joindre le recto et le verso de votre carte CIN.');
      }
      if (['image/jpeg', 'image/png'].indexOf(f.type) === -1) {
        return stop(e, 'Les images de la carte CIN doivent être au format JPG ou PNG.');
      }
      if (f.size > 5 * 1024 * 1024) {
        return stop(e, 'Chaque image de la carte CIN ne doit pas dépasser 5 Mo.');
      }
    }

    var age = (Date.now() - new Date(v('naiss')).getTime()) / 31557600000;
    if (age < 18 || age > 65) {
      return stop(e, 'Vous devez avoir entre 18 et 65 ans pour candidater.');
    }
    if (!/^\d{8}$/.test(v('cin'))) {
      return stop(e, 'Le CIN doit contenir 8 chiffres.');
    }
    if (!/^\S+@\S+\.\S+$/.test(v('mail'))) {
      return stop(e, 'Adresse email invalide.');
    }
    if (Number(v('poids')) < 50) {
      return stop(e, 'Un poids minimum de 50 kg est requis pour donner.');
    }
    if (!document.getElementById('consent').checked) {
      return stop(e, 'Vous devez accepter le traitement de vos informations.');
    }

    // Tout est valide : on demande confirmation avant l'envoi réel
    if (!modalConfirmation || !recap) return;   // pas de fenêtre : envoi direct
    e.preventDefault();
    remplirRecap();
    modalConfirmation.show();
  });

  // « Oui, envoyer » : envoi réel du formulaire à la vue Django
  var confirmer = document.getElementById('btn-confirmer');
  if (confirmer) {
    confirmer.addEventListener('click', function () {
      this.disabled = true;
      form.submit();
    });
  }
})();