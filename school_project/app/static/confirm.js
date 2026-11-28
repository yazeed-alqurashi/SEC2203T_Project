// Asks for confirmation before submitting any form that has a data-confirm attribute.
// Kept in a file because the Content-Security-Policy header blocks inline scripts.
document.addEventListener("submit", function (event) {
  var message = event.target.getAttribute("data-confirm");
  if (message && !window.confirm(message)) event.preventDefault();
});
