<?php
// Dati sintetici e utente di prova: dipendente non amministratore, con i permessi di vendita.
require '/var/www/html/master.inc.php';
foreach (['societe/class/societe', 'contact/class/contact', 'product/class/product',
    'commande/class/commande', 'compta/facture/class/facture'] as $file) {
    require_once DOL_DOCUMENT_ROOT.'/'.$file.'.class.php';
}

function done($result, $what, $object = null)
{
    if ($result <= 0) {
        $reason = $object ? implode(' ', array_merge([$object->error], $object->errors)) : '';
        fwrite(STDERR, "Dati di prova non creati: $what $reason\n");
        exit(1);
    }
    return $result;
}

$db->begin();
$user->fetch('', 'amministratore');
$user->loadRights();
$employee = new User($db);
$employee->login = getenv('SEED_USERNAME');
$employee->lastname = 'Prova';
$employee->email = getenv('SEED_EMAIL');
$employee->entity = 1;
done($employee->create($user), 'utente');
if (!is_string($employee->setPassword($user, getenv('SEED_PASSWORD')))) {
    done(0, 'password');
}
foreach (['societe', 'produit', 'commande', 'facture', 'propale'] as $module) {
    done($employee->addrights(0, $module), "permessi $module");
}

$now = dol_now();
$products = [];
foreach (['Asse di rovere' => 40, 'Colla per legno' => 6, 'Vite in ottone' => 1] as $label => $price) {
    $product = new Product($db);
    $product->ref = 'P'.(count($products) + 1);
    $product->label = $label;
    $product->price = $price;
    $product->price_base_type = 'HT';
    $product->tva_tx = 22;
    $product->status = $product->status_buy = 1;
    done($product->create($user), 'prodotto', $product);
    $products[] = $product;
}
foreach (['Falegnameria Azzurra', 'Mobili Verdi', 'Arredi Rossi'] as $index => $name) {
    $client = new Societe($db);
    $client->name = $name;
    $client->client = 1;
    $client->code_client = 'auto';
    $client->town = 'Bari';
    done($client->create($user), 'cliente', $client);
    $contact = new Contact($db);
    $contact->socid = $client->id;
    $contact->lastname = "Referente $index";
    $contact->statut = 1;
    done($contact->create($user), 'contatto');
    foreach ([new Commande($db), new Facture($db)] as $document) {
        $document->socid = $client->id;
        $document->date = $now;
        $document->date_commande = $now;
        $document->type = 0;
        done($document->create($user), 'documento', $document);
        foreach ($products as $product) {
            $line = [$product->label, $product->price, 2, 22, 0, 0, $product->id];
            done($document->addline(...$line), 'riga');
        }
        if ($index < 2) {
            $confirmed = $document instanceof Facture
                ? $document->validate($user) : $document->valid($user);
            done($confirmed, 'conferma', $document);
        }
    }
}
$db->commit();
echo "Dati di prova creati\n";
