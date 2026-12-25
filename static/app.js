const form = document.getElementById("productForm");
const ourTable = document.getElementById("ourProducts");
const externalTable = document.getElementById("externalProducts");
const externalStatus = document.getElementById("externalStatus");
const formError = document.getElementById("formError");
let editingId = null; // null = adding a new product, a number = editing that product

// Creates one table cell with plain text (textContent is safe against HTML injection)
function cell(value) {
  const td = document.createElement("td");
  td.textContent = value;
  return td;
}

function productRow(product) {
  const tr = document.createElement("tr");
  tr.appendChild(cell(product.id));
  tr.appendChild(cell(product.name));
  tr.appendChild(cell(Number(product.price).toFixed(2) + " PLN"));
  tr.appendChild(cell(product.category));
  tr.appendChild(cell(product.description));
  return tr;
}

async function loadInfo() {
  const response = await fetch("/api/info");
  const info = await response.json();
  document.getElementById("storeName").textContent = info.store;
  document.title = info.store;
}

// ---------- Our products (local database) ----------
async function loadOurProducts() {
  const response = await fetch("/api/products");
  const products = await response.json();
  ourTable.innerHTML = "";
  for (const product of products) {
    const tr = productRow(product);
    const actions = document.createElement("td");

    const editBtn = document.createElement("button");
    editBtn.textContent = "Edit";
    editBtn.className = "edit";
    editBtn.addEventListener("click", () => startEdit(product));

    const deleteBtn = document.createElement("button");
    deleteBtn.textContent = "Delete";
    deleteBtn.className = "delete";
    deleteBtn.addEventListener("click", () => deleteProduct(product.id));

    actions.append(editBtn, " ", deleteBtn);
    tr.appendChild(actions);
    ourTable.appendChild(tr);
  }
}

function startEdit(product) {
  editingId = product.id;
  document.getElementById("name").value = product.name;
  document.getElementById("price").value = product.price;
  document.getElementById("category").value = product.category;
  document.getElementById("description").value = product.description;
  document.getElementById("formTitle").textContent = "Edit product #" + product.id;
  document.getElementById("saveBtn").textContent = "Save";
  document.getElementById("cancelBtn").hidden = false;
}

function resetForm() {
  editingId = null;
  form.reset();
  formError.textContent = "";
  document.getElementById("formTitle").textContent = "Add product";
  document.getElementById("saveBtn").textContent = "Add";
  document.getElementById("cancelBtn").hidden = true;
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const product = {
    name: document.getElementById("name").value.trim(),
    price: Number(document.getElementById("price").value),
    category: document.getElementById("category").value.trim(),
    description: document.getElementById("description").value.trim(),
  };

  const url = editingId === null ? "/api/products" : "/api/products/" + editingId;
  const method = editingId === null ? "POST" : "PUT";
  const response = await fetch(url, {
    method: method,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(product),
  });

  if (!response.ok) {
    formError.textContent = "Error " + response.status + ": check the fields";
    return;
  }
  resetForm();
  loadOurProducts();
});

document.getElementById("cancelBtn").addEventListener("click", resetForm);

async function deleteProduct(id) {
  if (!confirm("Delete product #" + id + "?")) return;
  await fetch("/api/products/" + id, { method: "DELETE" });
  loadOurProducts();
}

// ---------- External products (our backend calls the partner API) ----------
async function loadExternalProducts() {
  externalStatus.textContent = "Loading from partner (may take up to a minute if the partner server is waking up)...";
  externalTable.innerHTML = "";
  try {
    const response = await fetch("/api/external-products");
    const data = await response.json();
    if (!data.available) {
      externalStatus.textContent = data.message + ". Our own products still work.";
      return;
    }
    externalStatus.textContent = "Source: " + data.source;
    for (const product of data.products) {
      externalTable.appendChild(productRow(product));
    }
  } catch (error) {
    externalStatus.textContent = "Could not load external products.";
  }
}

document.getElementById("reloadExternal").addEventListener("click", loadExternalProducts);

loadInfo();
loadOurProducts();
loadExternalProducts();
