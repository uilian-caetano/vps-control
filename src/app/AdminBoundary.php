<?php
declare(strict_types=1);

namespace VpsControl;

use PDO;

/**
 * Existing deployments have exactly one bootstrap administrator.
 * Until tenant authentication is implemented, fail closed for any other identity.
 * Never infer administrative authority from a submitted role, username or site ID.
 */
final class AdminBoundary
{
    public static function allows(PDO $db, array $session): bool
    {
        $id=$session['administrator_id']??null;
        if ((!is_int($id) && (!is_string($id) || !ctype_digit($id))) || (int)$id<1) return false;
        $query=$db->query('SELECT id FROM administrators ORDER BY id LIMIT 2');
        $ids=$query->fetchAll(PDO::FETCH_COLUMN);
        return count($ids)===1 && (int)$ids[0]===(int)$id
            && (int)$db->query('SELECT COUNT(*) FROM administrator_bootstrap WHERE singleton=1')->fetchColumn()===1;
    }
}
