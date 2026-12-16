(function () {
  function handleFileChange(input) {
    var wrap = input.closest ? input.closest('.pw-img-preview-wrap') : null;
    if (!wrap) return;

    var box = wrap.querySelector('.pw-img-preview-box');
    var img = wrap.querySelector('.pw-admin-img-preview');
    var warning = wrap.querySelector('.pw-img-size-warning');
    var maxMb = parseFloat(wrap.getAttribute('data-max-mb') || '8');
    if (!box || !img) return;

    var file = input.files && input.files[0];
    if (warning) {
      warning.style.display = 'none';
      warning.textContent = '';
    }
    if (!file) return;

    if (maxMb > 0 && file.size > maxMb * 1024 * 1024) {
      var actualMb = (file.size / (1024 * 1024)).toFixed(1);
      if (warning) {
        warning.textContent =
          'Selected file is ' + actualMb + ' MB — maximum allowed size is ' + maxMb + ' MB. Please choose a smaller image.';
        warning.style.display = 'block';
      }
    }

    if (!file.type || file.type.indexOf('image/') !== 0) {
      return;
    }
    var objectUrl = URL.createObjectURL(file);
    img.src = objectUrl;
    box.style.display = 'block';
  }

  document.addEventListener('change', function (evt) {
    var target = evt.target;
    if (target && target.tagName === 'INPUT' && target.type === 'file') {
      handleFileChange(target);
    }
  });
})();
