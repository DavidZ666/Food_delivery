// links to the staff pages for the account page (#142). no DOM code here.
// later staff pages add an entry with the roles that may open them

const LINKS = [
  { href: "manage-orders.html", label: "Order board", roles: ["restaurant_owner", "admin"] },
  { href: "manage-menu.html", label: "Manage Menu", roles: ["restaurant_owner", "admin"] },
  { href: "dispatch.html", label: "Dispatch", roles: ["admin"] },
  { href: "my-deliveries.html", label: "My deliveries", roles: ["driver"] },
  { href: "reports.html", label: "Reports", roles: ["admin"] },
];

export function staffLinks(role) {
  return LINKS
    .filter((link) => link.roles.includes(role))
    .map(({ href, label }) => ({ href, label }));
}
