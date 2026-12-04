import { test as base, expect } from "@playwright/test";
import { mkdtemp, copyFile, readFile, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { spawn } from "node:child_process";
import { createServer } from "node:net";
import { setTimeout } from "node:timers/promises";
import assert from "node:assert/strict";

export { expect };

// Test-only restaurant owner for management writes (#78).
const MANAGER = {
  id: 1, name: "Manager", email: "manager@example.com", phone: "250-555-0100",
  delivery_address: { address: "1 Main St", city: "Kelowna", province: "BC", postal_code: "V1V 1V1" },
  password_hash: "scrypt$16384$8$1$b8be40fc497f6b11c4da3573b50facbe$4c3b06cc8be295a3765b090a4b49ff0aa81a4aa29f0956d9d2ee1c58d916edb63d566caa7a2eb6e6c0e730b638f14728148e66b03d91c58cc9fc2723a07e8624",
  role: "restaurant_owner", is_active: true,
};

export const MANAGER_CREDENTIALS = { email: MANAGER.email, password: "manager-test-password" };

// Test-only admin (dispatch, reports) and driver for the fulfillment tests (#166).
const ADMIN = {
  id: 2, name: "Ada Admin", email: "admin@example.com", phone: "250-555-0101",
  delivery_address: { address: "2 Main St", city: "Kelowna", province: "BC", postal_code: "V1V 1V1" },
  password_hash: "scrypt$16384$8$1$c11744a54fc9307d5af105298d50e328$b779094293e4c2f5d164eba77f2e6a0b11bb8875757df5a5ab42552e095b6396a4746abef98c0258366dd3db2babc31f73dc7ee3281491def8ecc963227c3774",
  role: "admin", is_active: true,
};

const DRIVER = {
  id: 3, name: "Dana Driver", email: "driver@example.com", phone: "250-555-0102",
  delivery_address: { address: "3 Main St", city: "Kelowna", province: "BC", postal_code: "V1V 1V1" },
  password_hash: "scrypt$16384$8$1$c6dc57b56fc58cd8b1610e25e4235d88$02e18ca07a3c10eac562094bafcbbadc193766854200c32976107a145de74b8476c63b34b8a7ad35a8d7e21546fb7be5d07579ca5a8a51452aa0338dd512a0f6",
  role: "driver", is_active: true,
};

export const ADMIN_CREDENTIALS = { email: ADMIN.email, password: "admin-test-password" };
export const DRIVER_CREDENTIALS = { email: DRIVER.email, password: "driver-test-password" };
export const DRIVER_NAME = DRIVER.name;

// Sign in through the UI (#95); lands on the account page.
export async function signInThroughUi(page, app, { email, password }) {
  await page.goto(`${app.url}/app/sign-in.html`);
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.locator("#account-email")).toHaveText(email);
}

async function readOptional(path) {
  try {
    return await readFile(path);
  } catch (error) {
    if (error.code === "ENOENT") return null;
    throw error;
  }
}

export const test = base.extend({
  app: async ({}, use) => {
    const root = process.cwd();
    const directory = await mkdtemp(join(tmpdir(), "bytebites-browser-"));
    const filenames = [
      "restaurants.json",
      "products.json",
      "customers.json",
      "carts.json",
      "orders.json",
      "product_ids.json",
    ];

    const originals = await Promise.all(
      filenames.map((name) => readOptional(join(root, "data", name)))
    );

    // Browser tests use their own restaurant/menu fixtures, independent of the
    // committed demo data in data/ (#171).
    for (const name of ["restaurants.json", "products.json"]) {
      await copyFile(join(root, "tests", "browser", "data", name), join(directory, name));
    }

    // Every test starts with isolated customer/cart/order storage.
    await writeFile(
      join(directory, "customers.json"),
      JSON.stringify([MANAGER, ADMIN, DRIVER])
    );
    await writeFile(join(directory, "carts.json"), "[]");
    await writeFile(join(directory, "orders.json"), "[]");
    const socket = createServer();
    await new Promise((done) => socket.listen(0, "127.0.0.1", done));
    const port = socket.address().port;
    await new Promise((done) => socket.close(done));
    const url = `http://127.0.0.1:${port}`;
    let server;
    let stopped;
    let output = "";
    async function start() {
      server = spawn(process.env.FOOD_DELIVERY_PYTHON || resolve(".venv/bin/python"),
        ["-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", String(port)],
        { cwd: root, env: { ...process.env, FOOD_DELIVERY_DATA_DIR: directory, PYTHONDONTWRITEBYTECODE: "1" },
          stdio: ["ignore", "pipe", "pipe"] });
      stopped = new Promise((done) => { server.once("exit", done); server.once("error", done); });
      server.stdout.on("data", (chunk) => { output += chunk; });
      server.stderr.on("data", (chunk) => { output += chunk; });
      for (let i = 0; i < 100; i++) {
        if (server.exitCode !== null) throw new Error(`Server failed: ${output}`);
        try { if ((await fetch(`${url}/health`)).ok) return; } catch {}
        await setTimeout(50);
      }
      throw new Error(`Server did not start: ${output}`);
    }
    async function stop() {
      if (!server || server.exitCode !== null) return;
      server.kill("SIGTERM");
      await Promise.race([stopped, setTimeout(3000)]);
      if (server.exitCode === null) { server.kill("SIGKILL"); await stopped; }
    }
    try {
      await start();
      // Sessions are in memory: sign in again after each restart.
      const signIn = async () => {
        const response = await fetch(`${url}/auth/login`, {
          method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify(MANAGER_CREDENTIALS),
        });
        assert.equal(response.status, 200);
        return (await response.json()).access_token;
      };
      await use({ url, directory, signIn, restart: async () => { await stop(); await start(); } });
    } finally {
      await stop();

      try {
        for (const [index, name] of filenames.entries()) {
          assert.deepEqual(
            await readOptional(join(root, "data", name)),
            originals[index],
            `Source data/${name} changed during browser tests`
          );
        }
      } finally {
        await rm(directory, { recursive: true, force: true });
      }
    }
  },
});
