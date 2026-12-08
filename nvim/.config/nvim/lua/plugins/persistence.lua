return {
  {
    'folke/persistence.nvim',
    event = 'BufReadPre',

    config = function()
      require('persistence').setup {
        dir = vim.fn.stdpath 'state' .. '/sessions/',
        options = {
          'buffers',
          'curdir',
          'tabpages',
          'winsize',
        },
        need = 1,
        branch = true,
      }

      -- Exclude Neo-tree when saving sessions.
      vim.api.nvim_create_autocmd('User', {
        pattern = 'PersistenceSavePre',
        callback = function()
          vim.cmd 'Neotree close'
        end,
      })

      -- Close Neo-tree if an old session restores it.
      vim.api.nvim_create_autocmd('User', {
        pattern = 'PersistenceLoadPost',
        callback = function()
          vim.cmd 'Neotree close'
        end,
      })
    end,
  },
}
