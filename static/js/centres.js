// Carte des centres (Leaflet + OpenStreetMap) et tri par distance selon la position.
(function () {
  var conteneur = document.getElementById('carte-centres');
  var donnees = document.getElementById('centres-data');
  if (!conteneur || !donnees || typeof L === 'undefined') return;

  var centres = JSON.parse(donnees.textContent);
  var liste = document.getElementById('centres-liste');
  var items = Array.prototype.slice.call(liste.querySelectorAll('.centre-item'));
  var bouton = document.getElementById('btn-position');
  var statut = document.getElementById('position-statut');

  // --- Carte centrée sur la Tunisie
  var carte = L.map(conteneur, { scrollWheelZoom: false }).setView([34.2, 9.6], 6);
  L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
    maxZoom: 19,
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
  }).addTo(carte);
  carte.once('focus', function () { carte.scrollWheelZoom.enable(); });

  // --- Un repère par centre
  var reperes = centres.map(function (c, i) {
    var contenu = document.createElement('div');
    var titre = document.createElement('strong');
    titre.textContent = c.nom;
    var adresse = document.createElement('div');
    adresse.textContent = c.adresse;
    contenu.appendChild(titre);
    contenu.appendChild(adresse);

    var repere = L.marker([c.lat, c.lng]).addTo(carte).bindPopup(contenu);
    repere.on('click', function () { activer(i, false); });
    return repere;
  });

  function activer(i, deplacerCarte) {
    items.forEach(function (el) { el.classList.remove('actif'); });
    var item = items[i];
    item.classList.add('actif');
    if (deplacerCarte) {
      carte.flyTo([centres[i].lat, centres[i].lng], 10, { duration: 0.8 });
      reperes[i].openPopup();
    }
  }

  items.forEach(function (el) {
    el.addEventListener('click', function (e) {
      if (e.target.closest('a')) return;           // laisse les liens fonctionner
      activer(parseInt(el.dataset.index, 10), true);
    });
  });

  // --- Distance à vol d'oiseau (formule de haversine)
  function distanceKm(lat1, lng1, lat2, lng2) {
    var rad = Math.PI / 180;
    var dLat = (lat2 - lat1) * rad;
    var dLng = (lng2 - lng1) * rad;
    var a = Math.sin(dLat / 2) * Math.sin(dLat / 2) +
            Math.cos(lat1 * rad) * Math.cos(lat2 * rad) *
            Math.sin(dLng / 2) * Math.sin(dLng / 2);
    return 6371 * 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
  }

  var repereUtilisateur = null;

  function positionTrouvee(pos) {
    var lat = pos.coords.latitude;
    var lng = pos.coords.longitude;

    if (repereUtilisateur) carte.removeLayer(repereUtilisateur);
    repereUtilisateur = L.circleMarker([lat, lng], {
      radius: 9, color: '#ffffff', weight: 3, fillColor: '#0d6efd', fillOpacity: 1
    }).addTo(carte).bindTooltip('Vous êtes ici');

    var classes = centres.map(function (c, i) {
      return { i: i, km: distanceKm(lat, lng, c.lat, c.lng) };
    }).sort(function (a, b) { return a.km - b.km; });

    // Réordonne la liste du plus proche au plus éloigné et affiche les distances
    classes.forEach(function (r, rang) {
      var item = items[r.i];
      liste.appendChild(item);
      var distance = item.querySelector('.centre-distance');
      distance.textContent = '≈ ' + Math.round(r.km) + ' km';
      distance.hidden = false;
      item.querySelector('.centre-proche').hidden = rang !== 0;
    });

    var proche = classes[0];
    activer(proche.i, false);
    reperes[proche.i].openPopup();
    carte.fitBounds(
      L.latLngBounds([[lat, lng], [centres[proche.i].lat, centres[proche.i].lng]]),
      { padding: [50, 50], maxZoom: 11 }
    );

    statut.textContent = 'Centre le plus proche : ' + centres[proche.i].nom +
                         ' (≈ ' + Math.round(proche.km) + ' km à vol d’oiseau).';
    bouton.disabled = false;
    bouton.textContent = 'Actualiser ma position';
  }

  function positionRefusee(erreur) {
    var messages = {
      1: 'Localisation refusée. Autorisez-la dans votre navigateur ou choisissez un centre dans la liste.',
      2: 'Position indisponible pour le moment. Choisissez un centre dans la liste.',
      3: 'La localisation a pris trop de temps. Réessayez.'
    };
    statut.textContent = messages[erreur.code] || 'Impossible de vous localiser.';
    bouton.disabled = false;
  }

  bouton.addEventListener('click', function () {
    if (!navigator.geolocation) {
      statut.textContent = 'Votre navigateur ne gère pas la localisation.';
      return;
    }
    if (window.isSecureContext === false) {
      statut.textContent = 'La localisation nécessite une connexion sécurisée (HTTPS).';
      return;
    }
    statut.textContent = 'Localisation en cours…';
    bouton.disabled = true;
    navigator.geolocation.getCurrentPosition(positionTrouvee, positionRefusee, {
      enableHighAccuracy: false, timeout: 10000, maximumAge: 60000
    });
  });
})();