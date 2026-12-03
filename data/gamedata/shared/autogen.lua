-- ����� ���������
Autogen =
{
    sellCreditsPrice    = 1,    -- ���� ������� �� ������
    upgradeModPerLevel  = 0.2,  -- ������� ������� ����������� �������� �� ������� ��������

    -- ������� ��� ���������� ��������� ������ �������� (������� ����� ��������/����� ��� ��������, ������� ���� ����� � �������� ������ ��� �������� ������ �������)
    -- base + ( ( pow( affix_sum * ( 1 + average_roll ) * ( 1 + ( average_rank / rank_coef ) * base_coef ), 2) / divide_coef ) * upgrade_coef )
    -- ��� average_roll - ������� ����, average_rank - ������� ���� ��������, affix_sum - ��������� ����������� ��������� ���� �������� (���� cost_coef � ��������)

    -- ����� �������������
    rank_coef       = 15,               -- ����������� ������� �������� ����� �������� �� ���� ������
    upgrade_coefs   = { 1, 2, 3, 10 },  -- ��������� ���� ��� ������� ��������

    -- ������������ ��� ������� ��������� �������� � �����
    upgradeExpPriceCoeffs =
    {
        base        = 0,        -- ������� ���������
        base_coef   = 0.3,      -- ������� ����������� �������� �����
        divide_coef = 0.05,     -- ������� ����������� ������
    },

    dismantleCreditsPriceCoeffs =
    {
        base        = 500000,   -- ������� ���������
        base_coef   = 150,      -- ������� ����������� �������� �����
        divide_coef = 0.5,      -- ������� ����������� ������
    },

    dismantleGoldPriceCoeffs =
    {
        base        = 10,       -- ������� ���������
        base_coef   = 1.5,      -- ������� ����������� �������� �����
        divide_coef = 0.5,      -- ������� ����������� ������
    },

    -- ����������� ��� ������� ����, ������� ������ ���� ����� � �������� ������ ��� �������� ������� ������ (���������� �� ��������� �������� ������)
    donate_coef = 0.2,

    -- ����������� ��� ������� ��������� �������� � ��������
    credits_coef = 1000,
}

AutogenClass =
{
    COMMON      = 0,
    BALANCED    = 1,
    SPECIAL     = 2,
    DOUBLE      = 3,
}

AutogenAffixGroup =
{
    COMMON      = 1,
    BALANCED    = 2,
    SPECIAL     = 3,
}

Affixes = {}
Affixes[ AutogenAffixGroup.COMMON ] = {}
Affixes[ AutogenAffixGroup.BALANCED ] = {}
Affixes[ AutogenAffixGroup.SPECIAL ] = {}

sys.execscript( 'gamedata/def/ex/autogen_common.lua' )
sys.execscript( 'gamedata/def/ex/autogen_balanced.lua' )
sys.execscript( 'gamedata/def/ex/autogen_special.lua' )
sys.execscript( 'gamedata/def/ex/autogen_guns.lua' )

-- �������� ����, ������� �������� � �� ����� ����� ������� ������ ����� ��������
-- ������ ������ ������� �������, �.�. ����� ��� ���������� ������ ������ ����������� � �� ���������� ����� ����������� ������
AutogenClassDesc =
{
    [ AutogenClass.COMMON ] =
    {
        gold_dismantle = false,
        affixes =
        {
            { affix = AutogenAffixGroup.COMMON, min_rank = 4 },
            { affix = AutogenAffixGroup.COMMON, min_rank = 4 },
            { affix = AutogenAffixGroup.COMMON, min_rank = 10 },
            { affix = AutogenAffixGroup.COMMON, min_rank = 15 },
        }
    },

    [ AutogenClass.BALANCED ] =
    {
        gold_dismantle = false,
        affixes =
        {
            { affix = AutogenAffixGroup.BALANCED, min_rank = 5 },
            { affix = AutogenAffixGroup.COMMON, min_rank = 5 },
            { affix = AutogenAffixGroup.COMMON, min_rank = 10 },
            { affix = AutogenAffixGroup.COMMON, min_rank = 15 },
        }
    },

    [ AutogenClass.SPECIAL ] =
    {
        gold_dismantle = true,
        affixes =
        {
            { affix = AutogenAffixGroup.SPECIAL, min_rank = 7 },
            { affix = AutogenAffixGroup.COMMON, min_rank = 7 },
            { affix = AutogenAffixGroup.COMMON, min_rank = 10 },
            { affix = AutogenAffixGroup.COMMON, min_rank = 15 },
        }
    },

    [ AutogenClass.DOUBLE ] =
    {
        gold_dismantle = true,
        affixes =
        {
            { affix = AutogenAffixGroup.SPECIAL, min_rank = 7 },
            { affix = AutogenAffixGroup.SPECIAL, min_rank = 7 },
            { affix = AutogenAffixGroup.COMMON, min_rank = 7 },
            { affix = AutogenAffixGroup.COMMON, min_rank = 10 },
            { affix = AutogenAffixGroup.COMMON, min_rank = 15 },
        }
    },
}
