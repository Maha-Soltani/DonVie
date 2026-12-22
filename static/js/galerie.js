// Galerie : met à jour le compteur « 2 / 5 » à chaque changement de photo.
(function () {
  var carousel = document.getElementById('galerieCarousel');
  var compteur = document.getElementById('galerie-compteur');
  if (!carousel || !compteur) return;

  var total = compteur.dataset.total;
  carousel.addEventListener('slid.bs.carousel', function (e) {
    compteur.textContent = (e.to + 1) + ' / ' + total;
  });
})();