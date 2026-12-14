(function () {
  function initImagePreviews(root) {
    var wraps = (root || document).querySelectorAll('.pw-img-preview-wrap');
    wraps.forEach(function (wrap) {
      if (wrap.dataset.pwPreviewBound === '1') return;
      wrap.dataset.pwPreviewBound = '1';

      var input = wrap.querySelector('input[type="file"]');
      var box = wrap.querySelector('.pw-img-preview-box');
      var img = wrap.querySelector('.pw-admin-img-preview');
      if (!input || !box || !img) return;

      input.addEventListener('change', function () {
        var file = input.files && input.files[0];
        if (!file || !file.type || file.type.indexOf('image/') !== 0) {
          return;
        }
        var objectUrl = URL.createObjectURL(file);
        img.src = objectUrl;
        box.style.display = 'block';
      });
    });
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', function () {
      initImagePreviews(document);
    });
  } else {
    initImagePreviews(document);
  }
})();

