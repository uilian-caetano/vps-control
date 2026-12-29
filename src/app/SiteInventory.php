<?php
declare(strict_types=1);

namespace VpsControl;

use DomainException;
use PDO;

final class SiteInventory
{
    public static function slug(string $slug): string
    {
        if (preg_match('/\A[a-z][a-z0-9-]{1,18}[a-z0-9]\z/D', $slug) !== 1) {
            throw new DomainException('Identificador de site inválido.');
        }
        return $slug;
    }

    public static function domain(string $domain, bool $local): string
    {
        if (strlen($domain) > 253 || strlen($domain) < 3 || $domain !== strtolower($domain) ||
            filter_var($domain, FILTER_VALIDATE_IP) !== false) {
            throw new DomainException('Domínio inválido.');
        }
        $labels = explode('.', $domain);
        if (count($labels) < 2 || ctype_digit((string) end($labels))) {
            throw new DomainException('Domínio inválido.');
        }
        foreach ($labels as $label) {
            if (preg_match('/\A[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\z/D', $label) !== 1) {
                throw new DomainException('Domínio inválido.');
            }
        }
        $tld = (string) end($labels);
        if (in_array($tld, ['local', 'localhost'], true) ||
            (!$local && in_array($tld, ['test', 'invalid', 'example'], true))) {
            throw new DomainException('Domínio reservado.');
        }
        return $domain;
    }

    public static function suggestSlug(PDO $database, string $domain, bool $local): string
    {
        self::requireSchema($database);
        self::domain($domain,$local);
        $base=str_replace('.','-',$domain);
        if (!preg_match('/\A[a-z]/D',$base)) $base='site-'.$base;
        $base=rtrim(substr($base,0,20),'-');
        if (strlen($base)<3) $base='site-'.$base;
        $query=$database->prepare('SELECT primary_domain FROM sites WHERE slug=?');
        $query->execute([$base]);
        $existing=$query->fetchColumn();
        if ($existing!==false && $existing!==$domain) {
            $base=rtrim(substr($base,0,13),'-').'-'.substr(hash('sha256',$domain),0,6);
            $query->execute([$base]);
            $existing=$query->fetchColumn();
            if ($existing!==false && $existing!==$domain) throw new DomainException('Escolha outro nome interno.');
        }
        return self::slug($base);
    }

    /** Only already-authorized Cloudflare zones permit prefix-only publishing. */
    public static function subdomainBases(?array $zones): array
    {
        $result=[];
        foreach ($zones??[] as $zone) {
            if (!is_array($zone)||($zone['mode']??null)!=='zone'||!is_string($zone['zone_name']??null)) continue;
            try {$name=self::domain($zone['zone_name'],false);}
            catch (DomainException) {continue;}
            $result[$name]=true;
        }
        $names=array_keys($result);sort($names,SORT_STRING);
        return $names;
    }

    public static function subdomain(mixed $prefix,mixed $base,array $allowed): string
    {
        if (!is_string($prefix)||!is_string($base)||!in_array($base,$allowed,true)) {
            throw new DomainException('Zona Cloudflare não autorizada.');
        }
        $prefix=strtolower(trim($prefix));
        if (!preg_match('/\A[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\z/D',$prefix)) {
            throw new DomainException('Use um único nome de subdomínio.');
        }
        return self::domain($prefix.'.'.self::domain($base,false),false);
    }

    public static function runtime(mixed $runtime): string
    {
        if (!is_string($runtime)||!in_array($runtime,['php','python-wsgi','python-asgi'],true)) {
            throw new DomainException('Tipo de aplicação inválido.');
        }
        return $runtime;
    }

    public static function register(PDO $database, string $slug, string $domain, bool $local, int $administrator, int $now, string $runtime='php'): int
    {
        self::requireSchema($database);self::runtime($runtime);
        if ($runtime!=='php'&&PanelDatabase::version($database)!==6) throw new DomainException('Inventário Python requer migração aprovada.');
        self::slug($slug);
        self::domain($domain, $local);
        if ($administrator < 1 || $now < 1) {
            throw new DomainException('Administrador ou horário inválido.');
        }
        return PanelDatabase::write($database, static function () use ($database, $slug, $domain, $local, $administrator, $now, $runtime): int {
            $version=PanelDatabase::version($database);
            if ($version===6) {
                $insert=$database->prepare('INSERT INTO sites (slug, primary_domain, php_version, local_only, created_by, created_at, runtime) VALUES (?, ?, ?, ?, ?, ?, ?)');
                $insert->execute([$slug,$domain,'8.4',(int)$local,$administrator,$now,$runtime]);
            } else {
                if ($runtime!=='php') throw new DomainException('Inventário Python indisponível.');
                $insert = $database->prepare('INSERT INTO sites (slug, primary_domain, php_version, local_only, created_by, created_at) VALUES (?, ?, ?, ?, ?, ?)');
                $insert->execute([$slug, $domain, '8.4', (int) $local, $administrator, $now]);
            }
            $id = (int) $database->lastInsertId();
            $insert = $database->prepare('INSERT INTO site_domains (site_id, domain, created_at) VALUES (?, ?, ?)');
            $insert->execute([$id, $domain, $now]);
            return $id;
        });
    }

    public static function addDomain(PDO $database, int $siteId, string $domain, int $now): void
    {
        self::requireSchema($database);
        $query = $database->prepare('SELECT local_only FROM sites WHERE id = ?');
        $query->execute([$siteId]);
        $local = $query->fetchColumn();
        if ($local === false || $now < 1) {
            throw new DomainException('Site ou horário inválido.');
        }
        self::domain($domain, (bool) $local);
        PanelDatabase::write($database, static function () use ($database, $siteId, $domain, $now): void {
            $insert = $database->prepare('INSERT INTO site_domains (site_id, domain, created_at) VALUES (?, ?, ?)');
            $insert->execute([$siteId, $domain, $now]);
        });
    }

    public static function domains(PDO $database, int $siteId): array
    {
        self::requireSchema($database);
        $query=$database->prepare('SELECT domain FROM site_domains WHERE site_id=? ORDER BY domain LIMIT 100');
        $query->execute([$siteId]);
        return $query->fetchAll(PDO::FETCH_ASSOC);
    }

    public static function addDraftDomain(PDO $database, int $siteId, string $domain, int $now): void
    {
        self::requireSchema($database);
        PanelDatabase::write($database, static function () use ($database,$siteId,$domain,$now): void {
            $query=$database->prepare("SELECT local_only FROM sites WHERE id=? AND state='draft'");
            $query->execute([$siteId]);
            $local=$query->fetchColumn();
            $query->closeCursor();
            if ($local===false || $now<1) throw new DomainException('Rascunho obrigatório.');
            self::domain($domain,(bool)$local);
            $count=$database->prepare('SELECT COUNT(*) FROM site_domains WHERE site_id=?');
            $count->execute([$siteId]);
            if ((int)$count->fetchColumn()>=100) throw new DomainException('Limite de domínios.');
            $insert=$database->prepare('INSERT INTO site_domains(site_id,domain,created_at) VALUES(?,?,?)');
            $insert->execute([$siteId,$domain,$now]);
        });
    }

    public static function publicationFingerprint(array $site,array $names): string
    {
        $id=(int)($site['id']??0);$created=(int)($site['created_at']??0);
        $slug=$site['slug']??null;$domain=$site['primary_domain']??null;
        $local=(int)($site['local_only']??-1);
        if ($id<1||$created<1||!is_string($slug)||!is_string($domain)||!in_array($local,[0,1],true)
            ||count($names)<1||count($names)>10||count(array_unique($names,SORT_STRING))!==count($names)) throw new DomainException('Inventario de publicacao invalido.');
        self::slug($slug);self::domain($domain,(bool)$local);
        foreach ($names as $name) {
            if (!is_string($name)) throw new DomainException();
            self::domain($name,(bool)$local);
        }
        if (!in_array($domain,$names,true)) throw new DomainException('Dominio principal ausente.');
        sort($names,SORT_STRING);
        // Canonical ASCII JSON: keys must match the root PublicationTarget.
        $runtime=self::runtime($site['runtime']??'php');
        $identity=['created_at'=>$created,'domain'=>$domain,'id'=>$id,'local'=>(bool)$local,'names'=>$names,'slug'=>$slug];
        // Legacy PHP journals preserve their original exact fingerprints.
        // Python choices are distinct immutable deployment identities.
        if ($runtime!=='php') $identity['runtime']=$runtime;
        ksort($identity,SORT_STRING);
        return hash('sha256',json_encode($identity,JSON_THROW_ON_ERROR));
    }

    public static function publicationTarget(PDO $database,string $slug): array
    {
        self::requireSchema($database);self::slug($slug);
        $column=PanelDatabase::version($database)===6?'runtime':"'php' AS runtime";
        $query=$database->prepare('SELECT id,slug,primary_domain,local_only,state,created_at,'.$column.' FROM sites WHERE slug=?');
        $query->execute([$slug]);$site=$query->fetch(PDO::FETCH_ASSOC);
        if (!$site||!in_array($site['state'],['draft','reserved','active'],true)) throw new DomainException('Site inexistente.');
        $query->closeCursor();
        $site['fingerprint']=self::publicationFingerprint($site,array_column(self::domains($database,(int)$site['id']),'domain'));
        return $site;
    }

    public static function list(PDO $database): array
    {
        self::requireSchema($database);
        $column=PanelDatabase::version($database)===6?'runtime':"'php' AS runtime";
        return $database->query('SELECT id, slug, primary_domain, php_version, local_only, state, created_at, '.$column.' FROM sites ORDER BY id DESC LIMIT 100')->fetchAll(PDO::FETCH_ASSOC);
    }

    private static function requireSchema(PDO $database): void
    {
        if (!in_array(PanelDatabase::version($database),[5,6],true)) {
            throw new DomainException('Migração do inventário pendente.');
        }
    }
}
