
function logout() {
  // Clear the tokens from local storage
  localStorage.removeItem("access_token");
  localStorage.removeItem("refresh_token");

  // Redirect to the login page
  alert("You have been logged out.");
  window.location.href = "/login_page/"; // Make sure this URL is correct
}